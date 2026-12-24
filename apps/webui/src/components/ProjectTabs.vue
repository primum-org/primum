<script setup lang="ts">
// In Primum Studio, the projects that are open, each a tab above the screens (decision
// 0063): one goes back to where the project was left, with what was typed in it, and is
// closed from its own tab.
import { RouterLink, useRoute, useRouter } from "vue-router";

import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";
import { closed, openProjects, type OpenProject } from "@/openProjects";

const route = useRoute();
const router = useRouter();

const shown = (open: OpenProject): boolean => route.name === "project" && route.params.id === open.id;
const nameOf = (open: OpenProject): string => open.name ?? t("projects.unnamed");

async function close(open: OpenProject): Promise<void> {
  const inSight = shown(open);
  const next = closed(open.id);
  // Only the one in sight leaves a hole to fill: the next project, or the list of them.
  if (inSight) await router.push(next?.at ?? { name: "projects" });
}
</script>

<template>
  <nav v-if="openProjects.length > 0" class="open-tabs" :aria-label="t('open.label')">
    <div v-for="open in openProjects" :key="open.id" class="open-tab" :class="{ shown: shown(open) }">
      <RouterLink class="open-link" :to="open.at" :aria-current="shown(open) ? 'page' : undefined">
        {{ nameOf(open) }}
      </RouterLink>
      <button class="open-close" type="button" :aria-label="t('open.close', { name: nameOf(open) })" @click="close(open)">
        <AppIcon name="u-x" />
      </button>
    </div>
  </nav>
</template>
