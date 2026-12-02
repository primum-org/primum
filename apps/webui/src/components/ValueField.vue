<script setup lang="ts">
// The field for a value of one of the types a variable or a constant has: a switch for a
// yes or no, a field for numbers (whole ones for an integer) or one for text.
import { computed } from "vue";

import ToggleField from "@/components/ToggleField.vue";
import { isNumeric, type Value } from "@/project";
import type { ValueType } from "@/variables";

const props = defineProps<{ type: ValueType; label: string; disabled?: boolean }>();
const value = defineModel<Value | "">({ required: true });

const on = computed({
  get: () => value.value === true,
  set: (answer: boolean) => {
    value.value = answer;
  },
});
const step = computed(() => (props.type === "integer" ? 1 : "any"));
</script>

<template>
  <ToggleField v-if="type === 'boolean'" v-model="on" :label="label" :disabled="disabled" />
  <label v-else class="form-field">
    <span>{{ label }}</span>
    <!-- A field reads what is typed as a number or as text from when it is made: one
         for each, so that a type that changes gets the field of its kind. -->
    <input v-if="isNumeric(type)" v-model="value" class="field" type="number" :step="step" :disabled="disabled">
    <input v-else v-model="value" class="field" type="text" :disabled="disabled">
    <slot></slot>
  </label>
</template>
