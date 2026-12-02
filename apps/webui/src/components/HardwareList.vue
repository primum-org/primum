<script setup lang="ts">
// The boards and the elements of a project, as its `.hw` files list them. A board is said
// with the name its profile gives its model, and an element with where its pin is on the
// header: both come from what the board knows (`known`), and are said as written while it
// has not answered.
import { computed } from "vue";

import type { KnownHardware, ProjectBody } from "@/api/types";
import { boardsOf, elementsOf, headerPinOf, profileOf, type BoardRead, type ElementRead } from "@/hardware";
import { t } from "@/i18n";

const props = defineProps<{ project: ProjectBody; known: KnownHardware | null }>();

const boards = computed(() => boardsOf(props.project));
const elements = computed(() => elementsOf(props.project));

const TYPES: Record<string, () => string> = {
  digital_output: () => t("hardware.type_digital_output"),
  digital_input: () => t("hardware.type_digital_input"),
  pwm_output: () => t("hardware.type_pwm_output"),
  i2c_device: () => t("hardware.type_i2c_device"),
};
// A type this screen has no name for is said as the file writes it.
const typeName = (element: ElementRead): string => TYPES[element.type]?.() ?? element.type;
const modelName = (board: BoardRead): string => profileOf(props.known, board.model)?.name ?? board.model;
const boardOf = (element: ElementRead): BoardRead | null =>
  boards.value.find((board) => board.id === element.board) ?? null;

function pinOf(element: ElementRead): string {
  if (element.pin === null) return "";
  const profile = profileOf(props.known, boardOf(element)?.model ?? "");
  const physical = profile === null ? null : headerPinOf(profile, element.pin);
  return physical === null
    ? t("hardware.gpio", { gpio: element.pin })
    : t("hardware.pin", { gpio: element.pin, physical });
}
</script>

<template>
  <section class="list" aria-labelledby="boards-heading">
    <h2 id="boards-heading">{{ t("hardware.boards") }}</h2>
    <p v-if="boards.length === 0" class="secondary">{{ t("hardware.no_boards") }}</p>
    <ul v-else>
      <li v-for="board in boards" :key="board.path + board.pointer" class="row">
        <span class="row-name">{{ board.name }}</span>
        <span class="row-facts secondary"><span>{{ modelName(board) }}</span></span>
      </li>
    </ul>
  </section>

  <section class="list" aria-labelledby="elements-heading">
    <h2 id="elements-heading">{{ t("hardware.elements") }}</h2>
    <p v-if="elements.length === 0" class="secondary">{{ t("hardware.no_elements") }}</p>
    <ul v-else>
      <li v-for="element in elements" :key="element.path + element.pointer" class="row">
        <span class="row-name">{{ element.name }}</span>
        <span class="row-facts secondary">
          <span>{{ typeName(element) }}</span>
          <span v-if="boardOf(element)">{{ boardOf(element)?.name }}</span>
          <span v-if="element.pin !== null">{{ pinOf(element) }}</span>
        </span>
      </li>
    </ul>
  </section>
  <p class="secondary">{{ t("hardware.read_only") }}</p>
</template>
