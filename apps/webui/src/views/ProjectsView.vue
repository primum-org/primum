<script setup lang="ts">
// The projects the board keeps, to be opened and changed, and where a project file is
// given to it or taken from it. A file of a project the board already keeps replaces it
// only after the person says so: what was changed on the board would be lost. Nothing here
// changes what the board runs.
import { nextTick, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { api, ApiError, MAX_PROJECT_BYTES } from "@/api/client";
import type { IssueBody, KeptProject, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import InfoHint from "@/components/InfoHint.vue";
import IssueList from "@/components/IssueList.vue";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { t } from "@/i18n";
import { problemOfAsking, problemOfOrder, type Problem } from "@/problem";
import { forgotten, session } from "@/session";
import { when } from "@/when";

const EXISTS = "project.exists";

const projects = ref<KeptProject[] | null>(null);
const problem = ref<Problem | null>(null);
// Why the board did not take the last file given, and the issues of the file if it has any.
const refused = ref<Problem | null>(null);
const issues = ref<readonly IssueBody[]>([]);
const stored = ref<ProjectBody | null>(null);
const working = ref(false);
// A file of a project the board already keeps, waiting for the person to say it replaces
// the one there: the revision it would replace, as the board said it.
const replacing = ref<{ file: File; revision: string; name: string } | null>(null);
// It offers every file: a phone tells files apart by a type, knows none for `.primum`, and
// would not let one be chosen. The board says whether what it is given is a project.
const picker = ref<HTMLInputElement | null>(null);
const confirmButton = ref<HTMLButtonElement | null>(null);
const heading = ref<HTMLElement | null>(null);

const nameOf = (kept: { name: string | null }): string => kept.name ?? t("projects.unnamed");

async function load(): Promise<void> {
  try {
    projects.value = (await api.projects()).projects;
    problem.value = null;
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten(false);
      return;
    }
    // Out of reach is said above every screen already, and the list is asked for again
    // when the board is back.
    const asking = problemOfAsking(failure);
    problem.value = asking === "offline" ? null : asking;
  }
}

// Asked for when the board is there, when it is back, and whenever the board says its
// projects changed: its count starts over with the service, so any other number is news.
// Each is watched by itself: a state that says the same of the projects (a beat, a
// variable, several a second during a show) asks for nothing.
watch(
  [() => session.online, () => session.state?.projects],
  ([online]) => {
    if (online) void load();
  },
  { immediate: true },
);

async function picked(): Promise<void> {
  const file = picker.value?.files?.[0];
  // Emptied, so that the same file can be given again after it was refused and fixed.
  if (picker.value) picker.value.value = "";
  if (file) await give(file, null);
}

async function give(file: File, replace: string | null): Promise<void> {
  refused.value = null;
  issues.value = [];
  stored.value = null;
  replacing.value = null;
  if (file.size > MAX_PROJECT_BYTES) {
    refused.value = { code: "project.too_large" };
    return;
  }
  working.value = true;
  try {
    stored.value = await api.storeProject(file, replace);
    await load();
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) await forgotten();
    else if (failure instanceof ApiError && failure.code === EXISTS) await askToReplace(file, failure);
    else {
      refused.value = problemOfOrder(failure);
      issues.value = failure instanceof ApiError ? failure.issues : [];
    }
  } finally {
    working.value = false;
  }
  if (replacing.value === null) heading.value?.focus();
}

// The board keeps this project already, and said which revision: replacing names it, so
// that a change made meanwhile from another device is not lost without being seen.
async function askToReplace(file: File, exists: ApiError): Promise<void> {
  await load();
  const kept = projects.value?.find((each) => each.id === exists.params.id);
  replacing.value = { file, revision: String(exists.params.revision), name: kept ? nameOf(kept) : file.name };
  await nextTick();
  confirmButton.value?.focus();
}

async function callOff(): Promise<void> {
  replacing.value = null;
  await nextTick();
  heading.value?.focus();
}
</script>

<template>
  <section class="list" aria-labelledby="projects-heading">
    <h2 id="projects-heading" ref="heading" tabindex="-1">{{ t("projects.heading") }}</h2>
    <p class="secondary">{{ t("projects.about") }}</p>
    <ProblemNotice v-if="problem" :problem="problem" />

    <p v-if="projects === null" class="secondary">{{ t("projects.unknown") }}</p>
    <p v-else-if="projects.length === 0" class="secondary">{{ t("projects.none") }}</p>
    <ul v-else>
      <li v-for="kept in projects" :key="kept.id" class="row">
        <RouterLink class="row-link" :to="{ name: 'project', params: { id: kept.id } }">
          <AppIcon name="u-seq" />
          <span class="row-name">
            <span>{{ nameOf(kept) }}</span>
            <span v-if="kept.changedAt" class="secondary">
              {{ t("projects.changed", { when: when(kept.changedAt) }) }}
            </span>
          </span>
          <AppIcon name="u-chev" />
        </RouterLink>
      </li>
    </ul>
  </section>

  <section class="panel" aria-labelledby="give-heading">
    <div class="headed">
      <h2 id="give-heading">{{ t("projects.give_heading") }}</h2>
      <InfoHint :about="t('projects.give_heading')" :text="t('projects.give_about')" />
    </div>
    <input
      ref="picker" type="file" hidden
      :aria-label="t('projects.give')" @change="picked"
    >
    <button
      class="button" type="button" :disabled="!session.online || working || replacing !== null"
      @click="picker?.click()"
    >
      {{ working ? t("projects.giving") : t("projects.give") }}
    </button>

    <div v-if="replacing" class="confirm" role="group" aria-labelledby="replace-confirm">
      <p id="replace-confirm">{{ t("projects.replace_confirm", { name: replacing.name }) }}</p>
      <div class="confirm-actions">
        <button
          ref="confirmButton" class="button" type="button" :disabled="!session.online"
          @click="give(replacing.file, replacing.revision)"
        >
          {{ t("projects.replace", { name: replacing.name }) }}
        </button>
        <button class="button" type="button" @click="callOff">{{ t("confirm.cancel") }}</button>
      </div>
    </div>

    <p v-if="stored" class="notice notice-success" role="status">
      <AppIcon name="s-ok" />
      <span class="notice-text">{{ t("projects.given", { name: nameOf(stored) }) }}</span>
    </p>
    <ProblemNotice v-if="refused" :problem="refused" />
    <IssueList v-if="issues.length > 0" :issues="issues" places />
  </section>
</template>
