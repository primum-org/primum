<script setup lang="ts">
// The days of the week a time or a window is for: one box a day, in the week's order.
import { dayName } from "@/automationNames";
import { DAYS, type Day } from "@/automations";
import { t } from "@/i18n";

defineProps<{ disabled?: boolean }>();
const days = defineModel<Day[]>({ required: true });
</script>

<template>
  <fieldset class="days">
    <legend>{{ t("automations.days") }}</legend>
    <label v-for="day in DAYS" :key="day" class="check">
      <input v-model="days" type="checkbox" :value="day" :disabled="disabled">
      <span>{{ dayName(day) }}</span>
    </label>
  </fieldset>
</template>
