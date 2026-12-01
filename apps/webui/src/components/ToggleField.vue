<script setup lang="ts">
// A yes or no of a form: its question, and a switch that says the answer in a word.
import { t } from "@/i18n";

defineProps<{ label: string; disabled?: boolean }>();
const on = defineModel<boolean>({ required: true });
</script>

<template>
  <div class="toggle-field">
    <span>{{ label }}</span>
    <button
      class="switch" type="button" :aria-pressed="on" :aria-label="label" :disabled="disabled"
      @click="on = !on"
    >
      <span class="switch-track" aria-hidden="true"><span class="switch-thumb"></span></span>
      <span class="switch-state">{{ on ? t("variable.true") : t("variable.false") }}</span>
    </button>
  </div>
</template>
