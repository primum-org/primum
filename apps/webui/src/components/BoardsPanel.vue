<script setup lang="ts">
// The boards of Primum Studio, as a database client lists its connections (decision 0060):
// the local simulator, which is the board serving this page, and the boards of the network
// Studio is paired with. A board is added by pairing with it here, as a program does
// (decision 0059): its code once, and the token it gives kept by the shell in the system's
// keychain. A board that knows Studio is opened from here: the screens become its own, and
// the page starts over for it (decision 0061).
import { nextTick, onMounted, ref } from "vue";

import { ApiError, serviceAt } from "@/api/client";
import { open as show, opened } from "@/board";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { t } from "@/i18n";
import { problemOfAsking, type Problem } from "@/problem";
import { ShellRefusal, type Connection, type Shell } from "@/studio";

const props = defineProps<{ shell: Shell }>();

const CODE_DIGITS = 6;
const MAX_NAME = 64;

/** How a board of the network is, as last asked: it knows Studio; it no longer does, or
 * the keychain lost its token, so it is to be paired again; or it did not answer. */
type Reach = "asking" | "paired" | "unpaired" | "offline";

const connections = ref<Connection[] | null>(null);
const reach = ref<Record<string, Reach>>({});
const refusal = ref<ShellRefusal | null>(null);

const adding = ref(false);
const address = ref("");
const code = ref("");
const name = ref("");
const busy = ref(false);
const problem = ref<Problem | null>(null);
const addressInvalid = ref(false);
const formRefusal = ref<ShellRefusal | null>(null);

const confirming = ref<string | null>(null);
// The board the screens are of: it does not change while the page lives.
const shown = opened();
const heading = ref<HTMLElement | null>(null);

async function load(): Promise<void> {
  try {
    connections.value = await props.shell.connections();
    refusal.value = null;
  } catch (failure) {
    refusal.value = shellRefusal(failure);
    return;
  }
  for (const connection of connections.value) void ask(connection);
}

async function ask(connection: Connection): Promise<void> {
  reach.value = { ...reach.value, [connection.id]: "asking" };
  // Asked for all at once: the answer is in hand before the others' are read.
  const found = await reachOf(connection);
  reach.value = { ...reach.value, [connection.id]: found };
}

async function reachOf(connection: Connection): Promise<Reach> {
  let token: string | null;
  try {
    token = await props.shell.token(connection.id);
  } catch {
    // The keychain would not say: the token cannot be used, as if it were gone.
    return "unpaired";
  }
  if (token === null) return "unpaired";
  try {
    const pairing = await serviceAt(connection.address, token).api.pairing();
    return pairing.required && pairing.device === null ? "unpaired" : "paired";
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) return "unpaired";
    return problemOfAsking(failure) === "offline" ? "offline" : "unpaired";
  }
}

function shellRefusal(failure: unknown): ShellRefusal {
  if (failure instanceof ShellRefusal) return failure;
  throw failure;
}

/** What a person types, as an address a page can ask: `primum.local:8080` is a board
 * speaking plain HTTP (decision 0034). Null for what is no address. */
function addressOf(typed: string): string | null {
  const trimmed = typed.trim();
  const written = trimmed.includes("://") ? trimmed : `http://${trimmed}`;
  try {
    const url = new URL(written);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    if (url.hostname === "" || url.pathname !== "/" || url.search !== "" || url.hash !== "") return null;
    return url.origin;
  } catch {
    return null;
  }
}

async function open(): Promise<void> {
  adding.value = true;
  await nextTick();
  document.getElementById("board-address")?.focus();
}

function close(): void {
  adding.value = false;
  address.value = "";
  code.value = "";
  name.value = "";
  problem.value = null;
  addressInvalid.value = false;
  formRefusal.value = null;
}

async function pair(): Promise<void> {
  problem.value = null;
  formRefusal.value = null;
  const at = addressOf(address.value);
  addressInvalid.value = at === null;
  if (at === null) return;
  busy.value = true;
  try {
    const paired = await serviceAt(at).api.pair(code.value.trim(), t("boards.device_name"));
    const kept = await props.shell.add(name.value.trim(), at, paired.token);
    close();
    await load();
    reach.value = { ...reach.value, [kept.id]: "paired" };
  } catch (failure) {
    if (failure instanceof ShellRefusal) formRefusal.value = failure;
    else problem.value = problemOfAsking(failure);
  } finally {
    busy.value = false;
  }
}

async function forget(connection: Connection): Promise<void> {
  busy.value = true;
  try {
    connections.value = await props.shell.forget(connection.id);
    refusal.value = null;
    // The screens were of the board forgotten: back to the local one.
    if (shown?.id === connection.id) show(null);
  } catch (failure) {
    refusal.value = shellRefusal(failure);
  } finally {
    busy.value = false;
    confirming.value = null;
  }
  await nextTick();
  heading.value?.focus();
}

/** A refusal of the shell as a person reads it, by its code written literally. */
function messageOf(refused: ShellRefusal): string {
  switch (refused.code) {
    case "connection.address_invalid":
      return t("boards.error.address_invalid");
    case "connection.unknown":
      return t("boards.error.unknown");
    case "connection.store_failed":
      return t("boards.error.store_failed");
    case "connection.keychain_failed":
      return t("boards.error.keychain_failed");
    default:
      return t("boards.error.shell_failed");
  }
}

function reachText(id: string): string {
  switch (reach.value[id]) {
    case "paired":
      return t("boards.reach.paired");
    case "unpaired":
      return t("boards.reach.unpaired");
    case "offline":
      return t("boards.reach.offline");
    default:
      return t("boards.reach.asking");
  }
}

onMounted(load);
</script>

<template>
  <section class="list boards" aria-labelledby="boards-heading">
    <h2 id="boards-heading" ref="heading" tabindex="-1">{{ t("boards.heading") }}</h2>
    <section v-if="refusal" class="notice notice-danger" role="alert">
      <div class="notice-text">
        <p>{{ messageOf(refusal) }}</p>
        <details v-if="refusal.detail">
          <summary>{{ t("error.detail") }}</summary>
          <pre>{{ refusal.detail }}</pre>
        </details>
      </div>
    </section>
    <ul>
      <li class="row" :aria-current="shown === null ? 'true' : undefined">
        <span class="row-name">{{ t("boards.local") }}</span>
        <span class="row-state secondary">{{ t("boards.local_state") }}</span>
        <span v-if="shown === null" class="board-open">{{ t("boards.opened") }}</span>
        <div v-else class="row-controls">
          <button
            class="button" type="button" :disabled="busy"
            :aria-label="t('boards.open_of', { name: t('boards.local') })" @click="show(null)"
          >
            {{ t("boards.open") }}
          </button>
        </div>
      </li>
      <li
        v-for="connection in connections ?? []" :key="connection.id" class="row" :data-reach="reach[connection.id]"
        :aria-current="shown?.id === connection.id ? 'true' : undefined"
      >
        <span class="row-name">
          {{ connection.name }}
          <span class="secondary board-address">{{ connection.address }}</span>
        </span>
        <span class="row-state secondary" role="status">{{ reachText(connection.id) }}</span>
        <span v-if="shown?.id === connection.id" class="board-open">{{ t("boards.opened") }}</span>
        <div class="row-controls">
          <!-- Only a board that has just said it knows Studio: another has nothing to show. -->
          <button
            v-if="shown?.id !== connection.id" class="button" type="button"
            :disabled="busy || reach[connection.id] !== 'paired'"
            :aria-label="t('boards.open_of', { name: connection.name })" @click="show(connection.id)"
          >
            {{ t("boards.open") }}
          </button>
          <button
            class="button" type="button" :disabled="busy || confirming !== null"
            :aria-label="t('boards.forget_of', { name: connection.name })" @click="confirming = connection.id"
          >
            {{ t("boards.forget") }}
          </button>
        </div>
        <div v-if="confirming === connection.id" class="row-note confirm" role="group" aria-labelledby="boards-confirm">
          <p id="boards-confirm">{{ t("boards.confirm", { name: connection.name }) }}</p>
          <div class="confirm-actions">
            <button class="button button-primary" type="button" :disabled="busy" @click="forget(connection)">
              {{ t("boards.forget_of", { name: connection.name }) }}
            </button>
            <button class="button" type="button" :disabled="busy" @click="confirming = null">
              {{ t("confirm.cancel") }}
            </button>
          </div>
        </div>
      </li>
    </ul>
    <button v-if="!adding" class="button" type="button" @click="open">{{ t("boards.add") }}</button>
    <form v-else class="form" @submit.prevent="pair">
      <h3>{{ t("boards.add") }}</h3>
      <p class="secondary">{{ t("boards.add_explain") }}</p>
      <label for="board-address">{{ t("boards.address") }}</label>
      <input
        id="board-address" v-model="address" class="field" type="text" inputmode="url"
        autocomplete="off" spellcheck="false" required :aria-invalid="addressInvalid"
        aria-describedby="board-address-hint"
      >
      <p id="board-address-hint" class="secondary">{{ t("boards.address_hint") }}</p>
      <p v-if="addressInvalid" class="notice notice-danger" role="alert">
        <span class="notice-text">{{ t("boards.error.address_invalid") }}</span>
      </p>
      <label for="board-code">{{ t("pairing.code") }}</label>
      <input
        id="board-code" v-model="code" class="field field-code" type="text" inputmode="numeric"
        autocomplete="one-time-code" pattern="[0-9]*" :maxlength="CODE_DIGITS" required
      >
      <label for="board-name">{{ t("boards.name") }}</label>
      <input id="board-name" v-model="name" class="field" type="text" :maxlength="MAX_NAME">
      <ProblemNotice v-if="problem" :problem="problem" />
      <section v-if="formRefusal" class="notice notice-danger" role="alert">
        <div class="notice-text">
          <p>{{ messageOf(formRefusal) }}</p>
          <details v-if="formRefusal.detail">
            <summary>{{ t("error.detail") }}</summary>
            <pre>{{ formRefusal.detail }}</pre>
          </details>
        </div>
      </section>
      <div class="confirm-actions">
        <button class="button button-primary" type="submit" :disabled="busy">{{ t("pairing.submit") }}</button>
        <button class="button" type="button" :disabled="busy" @click="close">{{ t("confirm.cancel") }}</button>
      </div>
    </form>
  </section>
</template>
