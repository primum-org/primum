<script setup lang="ts">
// The button that takes something out of a project, asked for twice since nothing is kept
// of what is deleted: the second time it says so, and which files seem to use it.
import { computed, nextTick, ref } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import type { Operation } from "@/generated/formats";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  name: string;
  operation: Operation;
  // Who would be left with a problem, by path, and the sentence that says so above them.
  // Asked only once deleting is: finding them reads every file of the project.
  users: () => readonly string[];
  used: string;
  change: Change;
  // Another change of the same thing is under way.
  busy?: boolean;
}>();

const { working, outcome, save } = useSaving(props.change);
const confirming = ref(false);
const found = computed(() => (confirming.value ? props.users() : []));
const confirmButton = ref<HTMLButtonElement | null>(null);
const deleteButton = ref<HTMLButtonElement | null>(null);

async function ask(): Promise<void> {
  confirming.value = true;
  await nextTick();
  confirmButton.value?.focus();
}

async function callOff(): Promise<void> {
  confirming.value = false;
  await nextTick();
  deleteButton.value?.focus();
}

async function remove(): Promise<void> {
  await save(props.operation);
  // Not deleted: it is still here, and says why under its button.
  confirming.value = false;
}
</script>

<template>
  <div v-if="confirming" class="confirm">
    <p>{{ t("files.delete_confirm", { name }) }}</p>
    <template v-if="found.length > 0">
      <p>{{ used }}</p>
      <ul class="paths">
        <li v-for="user in found" :key="user">{{ user }}</li>
      </ul>
    </template>
    <div class="confirm-actions">
      <button ref="confirmButton" class="button button-danger" type="button" :disabled="!session.online || working || busy" @click="remove">
        {{ working ? t("files.deleting") : t("files.delete_of", { name }) }}
      </button>
      <button class="button" type="button" :disabled="working" @click="callOff">
        {{ t("confirm.cancel") }}
      </button>
    </div>
  </div>
  <button
    v-else ref="deleteButton" class="button button-danger" type="button" :disabled="!session.online || working || busy"
    :aria-label="t('files.delete_of', { name })" @click="ask"
  >
    <AppIcon name="u-x" />
    {{ t("files.delete") }}
  </button>
  <SaveOutcome :saved="false" :outcome="outcome" />
</template>
