<script setup lang="ts">
// The parts a project is shown in, each a screen with an address of its own: going back
// and loading the page again stay on the part that was open.
import { RouterLink } from "vue-router";

import { t } from "@/i18n";
import { PARTS, type Part } from "@/parts";

// `sequence` is the one open in Sequences, if any: the link to that part leads back to it.
const props = defineProps<{ id: string; current: Part; sequence: string | null }>();

/** What the address of a part names after its word: the sequence that is open, for
 * Sequences; nothing for the others. */
const itemOf = (part: Part): string => (part === "sequences" ? (props.sequence ?? "") : "");

const NAMES: Record<Part, () => string> = {
  summary: () => t("editor.part_summary"),
  files: () => t("editor.part_files"),
  variables: () => t("editor.part_variables"),
  hardware: () => t("editor.part_hardware"),
  sequences: () => t("editor.part_sequences"),
  automations: () => t("editor.part_automations"),
};
</script>

<template>
  <nav class="parts" :aria-label="t('editor.parts')">
    <RouterLink
      v-for="part in PARTS" :key="part" class="part" :to="{ name: 'project', params: { id, part: part === 'summary' ? '' : part, item: itemOf(part) } }"
      :aria-current="part === current ? 'page' : undefined"
    >
      {{ NAMES[part]() }}
    </RouterLink>
  </nav>
</template>
