<script setup lang="ts">
// The hardware of a project, a section for each `.hw` file: its boards and its elements,
// each list ending with the form that makes a new one in that file. What the forms offer
// (models, pins, options) comes from what the board knows; while it has not said, what
// there is can be renamed and deleted, and nothing new is made. The hardware is of the
// whole project, whatever folder is chosen. A project without a `.hw` file offers to make
// one, in its own folder.
import { computed } from "vue";

import type { KnownHardware, ProjectBody } from "@/api/types";
import BoardForm from "@/components/BoardForm.vue";
import ElementForm from "@/components/ElementForm.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { newFile, ROOT } from "@/files";
import { hardwareFilesOf, offeredTypes } from "@/hardware";
import { t } from "@/i18n";
import { issuesAt } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{ project: ProjectBody; known: KnownHardware | null; folder: string; change: Change }>();

const files = computed(() => hardwareFilesOf(props.project));
const boards = computed(() => files.value.flatMap((file) => file.boards));
const elements = computed(() => files.value.flatMap((file) => file.elements));
const starting = useSaving(props.change);
const makes = computed(() => offeredTypes(props.known).length > 0);

// A form is of its board or element, whatever its place in the list; two with one id (a
// file made by hand) are told apart by their place.
function keyOf(all: readonly { id: string; pointer: string }[], one: { id: string; pointer: string }): string {
  const twin = all.some((other) => other.id === one.id && other.pointer !== one.pointer);
  return twin ? one.id + one.pointer : one.id;
}
</script>

<template>
  <div class="part-shown">
    <section v-if="files.length === 0" class="list" aria-labelledby="hardware-heading">
      <h2 id="hardware-heading">{{ t("editor.part_hardware") }}</h2>
      <p class="secondary">{{ t("hardware.no_file") }}</p>
      <button
        class="button" type="button" :disabled="!session.online || starting.working.value"
        @click="starting.save(newFile('hardware', ROOT).operation)"
      >
        {{ starting.working.value ? t("files.creating") : t("hardware.start") }}
      </button>
      <SaveOutcome :saved="false" :outcome="starting.outcome.value" />
    </section>
    <p v-if="folder !== ROOT" class="secondary">{{ t("hardware.of_project") }}</p>
    <section v-for="file in files" :key="file.path" class="list" :aria-label="file.path">
      <h2 class="file-heading">{{ file.path }}</h2>
      <h3>{{ t("hardware.boards") }}</h3>
      <p v-if="file.boards.length === 0" class="secondary">{{ t("hardware.no_boards") }}</p>
      <div class="folds">
        <BoardForm
          v-for="board in file.boards" :key="keyOf(file.boards, board)" :board="board" :file="file.id" :known="known"
          :elements="elements" :problems="issuesAt(project.problems, board.path, board.pointer)" :change="change"
        />
        <BoardForm
          v-if="file.id && known" :board="null" :file="file.id" :known="known" :elements="elements" :problems="[]"
          :change="change"
        />
      </div>
      <h3>{{ t("hardware.elements") }}</h3>
      <p v-if="file.elements.length === 0" class="secondary">{{ t("hardware.no_elements") }}</p>
      <div class="folds">
        <ElementForm
          v-for="element in file.elements" :key="keyOf(file.elements, element)" :element="element" :file="file.id"
          :project="project" :known="known" :boards="boards" :elements="elements"
          :problems="issuesAt(project.problems, element.path, element.pointer)" :change="change"
        />
        <ElementForm
          v-if="file.id && makes" :element="null" :file="file.id" :project="project" :known="known" :boards="boards"
          :elements="elements" :problems="[]" :change="change"
        />
      </div>
      <p v-if="!file.id" class="secondary">{{ t("values.file_unnamed") }}</p>
      <p v-else-if="known === null" class="secondary">{{ t("hardware.unknown") }}</p>
    </section>
  </div>
</template>
