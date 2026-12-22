<script setup lang="ts">
// In Primum Studio, the projects of the board the screens are of, under its boards: each
// a step away from any screen, as a database client lists what a connection holds
// (decision 0062). Giving the board a project file stays in the Projects screen.
import { ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { api } from "@/api/client";
import type { KeptProject } from "@/api/types";
import { t } from "@/i18n";
import { session } from "@/session";

const route = useRoute();
const projects = ref<KeptProject[] | null>(null);

async function load(): Promise<void> {
  try {
    projects.value = (await api.projects()).projects;
  } catch {
    // Why the board did not say is said above the screens, and by the Projects screen:
    // the list here stays as it was, and is asked for again when the board is back.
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
    <p v-if="projects === null" class="secondary">{{ t("projects.unknown") }}</p>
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
