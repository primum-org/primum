<script setup lang="ts">
// A project put to work on the board that keeps it, in two steps a person takes: it is
// prepared (the board builds its package and keeps it; nothing that runs changes) and then
// activated, which stops everything that runs and puts every output in its safe state
// first, as the words beside the button say. The board judges the project and the package;
// this says how the project stands (deploy.ts) and asks.
import { computed, nextTick, onUnmounted, ref, watch } from "vue";

import { api, ApiError } from "@/api/client";
import type { IssueBody, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import IssueList from "@/components/IssueList.vue";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { readyOf, standingOf } from "@/deploy";
import { t } from "@/i18n";
import { problemOfOrder, type Problem } from "@/problem";
import { forgotten, refreshPackages, session, showPackages } from "@/session";

const STALE = "project.revision_stale";

const props = defineProps<{ project: ProjectBody }>();
// The project is no longer the one shown: whoever shows it reads it again.
const emit = defineEmits<{ stale: [] }>();

const packages = computed(() => session.packages);
const standing = computed(() => (packages.value === null ? null : standingOf(packages.value, props.project)));
const ready = computed(() => (packages.value === null ? null : readyOf(packages.value, props.project)));
const working = ref<"prepare" | "activate" | null>(null);
const problem = ref<Problem | null>(null);
const issues = ref<readonly IssueBody[]>([]);
// The revision the last activation made here left running: said for as long as it is.
const activated = ref<string | null>(null);
const done = computed(() => standing.value === "current" && activated.value === props.project.revision);
const able = computed(() => session.online && working.value === null);
const name = computed(() => props.project.name ?? t("projects.unnamed"));
// The button pressed goes when its step is done: the section takes the focus.
const heading = ref<HTMLElement | null>(null);

onUnmounted(showPackages());
// What could not be asked for while the board was out of reach is asked for once it is
// back; and a project changed, here or elsewhere, may stand another way.
watch(
  [() => session.online, () => props.project.revision],
  ([online]) => {
    if (online) void refreshPackages();
  },
);

async function ask(step: "prepare" | "activate", order: () => Promise<void>): Promise<void> {
  working.value = step;
  problem.value = null;
  issues.value = [];
  try {
    await order();
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) await forgotten();
    else {
      problem.value = problemOfOrder(failure);
      if (failure instanceof ApiError) {
        issues.value = failure.issues;
        if (failure.code === STALE) emit("stale");
        // What the board refused may be refused because what is shown is old.
        void refreshPackages();
      }
    }
  } finally {
    working.value = null;
  }
  await nextTick();
  heading.value?.focus();
}

const prepare = (): Promise<void> =>
  ask("prepare", async () => {
    activated.value = null;
    session.packages = await api.buildPackage(props.project.id, props.project.revision);
  });

function activate(): Promise<void> {
  const kept = ready.value;
  if (kept === null) return Promise.resolve();
  return ask("activate", async () => {
    session.packages = await api.activatePackage(kept.hash);
    activated.value = kept.revision;
  });
}
</script>

<template>
  <section class="list" aria-labelledby="deploy-heading">
    <h2 id="deploy-heading" ref="heading" tabindex="-1">{{ t("deploy.heading") }}</h2>
    <ProblemNotice v-if="problem" :problem="problem" />
    <IssueList v-if="issues.length > 0" :issues="issues" places />

    <p v-if="packages === null || standing === null" class="secondary">{{ t("deploy.unknown") }}</p>
    <p v-else-if="standing === 'fixed'" class="secondary">{{ t("packages.fixed") }}</p>
    <div v-else class="panel">
      <p v-if="done" class="notice notice-success" role="status">
        <AppIcon name="s-ok" />
        <span class="notice-text">{{ t("deploy.done") }}</span>
      </p>
      <p v-else-if="standing === 'current'" class="stated">
        <AppIcon name="s-ok" />
        <span>{{ t("deploy.current") }}</span>
      </p>
      <p v-else-if="standing === 'behind'">{{ t("deploy.behind") }}</p>
      <p v-else-if="standing === 'other'">
        {{ t("deploy.other", { project: packages.running?.project ?? t("packages.unreadable") }) }}
      </p>
      <p v-else-if="standing === 'stopped'">{{ t("deploy.stopped") }}</p>
      <p v-else>{{ t("deploy.idle") }}</p>

      <template v-if="ready">
        <p class="stated">
          <AppIcon name="s-ok" />
          <span>{{ t("deploy.ready") }}</span>
        </p>
        <p>{{ t("packages.confirm", { project: name }) }}</p>
        <button
          class="button button-primary" type="button" :disabled="!able || session.state?.panic === true"
          @click="activate"
        >
          {{ working === "activate" ? t("packages.working") : t("packages.activate_of", { project: name }) }}
        </button>
        <p v-if="session.state?.panic" class="secondary">{{ t("packages.in_panic") }}</p>
      </template>
      <template v-else-if="standing !== 'current'">
        <p v-if="!project.valid" class="secondary">{{ t("deploy.invalid") }}</p>
        <p v-else class="secondary">{{ t("deploy.prepare_hint") }}</p>
        <button class="button" type="button" :disabled="!able || !project.valid" @click="prepare">
          {{ working === "prepare" ? t("deploy.preparing") : t("deploy.prepare") }}
        </button>
      </template>
    </div>
  </section>
</template>
