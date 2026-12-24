<script setup lang="ts">
// In Primum Studio, the projects of the board the screens are of, under its boards: each
// a step away from any screen, as a database client lists what a connection holds
// (decision 0062). Giving the board a project file stays in the Projects screen.
import { ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { api, ApiError } from "@/api/client";
import type { KeptProject } from "@/api/types";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { t } from "@/i18n";
import { problemOfAsking, type Problem } from "@/problem";
import { forgotten, session } from "@/session";

const route = useRoute();
const projects = ref<KeptProject[] | null>(null);
// Why the board gave no list, while there is none to show: "asking" would not be true.
const problem = ref<Problem | null>(null);

// Two answers may come in the other order than they were asked for: only the answer to
// the last asking is taken, or a list from before a change would stay until the next one.
let asking = 0;

async function load(): Promise<void> {
  asking += 1;
  const mine = asking;
  try {
    const answer = await api.projects();
    if (mine !== asking) return;
    projects.value = answer.projects;
    problem.value = null;
  } catch (failure) {
    if (failure instanceof ApiError && failure.unpaired) {
      await forgotten(false);
      return;
    }
    if (mine !== asking) return;
    // Out of reach is said above the screens, and the list is asked for again when the
    // board is back. A list there already stays as it was.
    const asked = problemOfAsking(failure);
    problem.value = asked === "offline" ? null : asked;
  }
}

// Asked for when the board is there, when it is back, and when it says its projects
// changed; never for a state that says the same of them.
watch(
  [() => session.online, () => session.state?.projects],
  ([online]) => {
    if (online) void load();
  },
  { immediate: true },
);

const shown = (kept: KeptProject): "page" | undefined =>
  route.name === "project" && route.params.id === kept.id ? "page" : undefined;
</script>

<template>
  <nav class="list tree" aria-labelledby="tree-heading">
    <h2 id="tree-heading">{{ t("tabs.projects") }}</h2>
    <ProblemNotice v-if="projects === null && problem" :problem="problem" />
    <p v-else-if="projects === null" class="secondary">{{ t("projects.unknown") }}</p>
    <p v-else-if="projects.length === 0" class="secondary">{{ t("projects.none") }}</p>
    <ul v-else>
      <li v-for="kept in projects" :key="kept.id">
        <RouterLink
          class="tree-link" :to="{ name: 'project', params: { id: kept.id } }" :aria-current="shown(kept)"
        >
          {{ kept.name ?? t("projects.unnamed") }}
        </RouterLink>
      </li>
    </ul>
  </nav>
</template>
