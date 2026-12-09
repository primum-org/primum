<script setup lang="ts">
// The parts a project is shown in, each a screen with an address of its own: going back
// and loading the page again stay on the part that was open.
import { RouterLink } from "vue-router";

import { t } from "@/i18n";
import { PARTS, type Part } from "@/parts";

defineProps<{ id: string; current: Part }>();

const NAMES: Record<Part, () => string> = {
  summary: () => t("editor.part_summary"),
  files: () => t("editor.part_files"),
  variables: () => t("editor.part_variables"),
  hardware: () => t("editor.part_hardware"),
  sequences: () => t("editor.part_sequences"),
};
</script>

<template>
  <nav class="parts" :aria-label="t('editor.parts')">
    <RouterLink
      v-for="part in PARTS" :key="part" class="part" :to="{ name: 'project', params: { id, part: part === 'summary' ? '' : part, item: '' } }"
      :aria-current="part === current ? 'page' : undefined"
    >
      {{ NAMES[part]() }}
    </RouterLink>
  </nav>
</template>
