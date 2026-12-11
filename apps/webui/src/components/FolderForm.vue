<script setup lang="ts">
// What is done with a whole folder: renamed (its name), moved (the folder it is inside,
// chosen among the ones there are) or deleted. Its name is one name: a bar typed in it is
// no folder inside another. There is no
// operation on a folder, so each of its files is moved or deleted in turn, each a change of
// the project: one the project refuses stops the rest, and the form says how far it got.
import { computed, ref } from "vue";

import SaveOutcome from "@/components/SaveOutcome.vue";
import {
  filesIn,
  folderDeletions,
  folderIn,
  folderMoves,
  folderMovesOnto,
  folderNameFor,
  folderOf,
  folderRows,
  isWithin,
  samePlace,
  type FileRead,
} from "@/files";
import { folderLabel } from "@/folderNames";
import { t } from "@/i18n";
import { useSeries, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  folder: string;
  what: "move" | "delete";
  // Every file of the project: the ones inside this folder are taken from them.
  files: readonly FileRead[];
  // Every folder there is: the ones this one can be put inside are taken from them.
  folders: readonly string[];
  change: Change;
  // Told once all of it is elsewhere. Not an event: by then the folder is gone, and this
  // form with it, and what is gone emits nothing.
  moved: (from: string, to: string) => void;
  // Told once every file of it is deleted, for the same reason.
  removed: (folder: string) => void;
}>();
const emit = defineEmits<{ close: [] }>();

const name = ref(props.folder.slice(props.folder.lastIndexOf("/") + 1));
const inside = ref(folderOf(props.folder));
const named = computed(() => folderNameFor(name.value) !== "");
// Where it would be: no folder is put inside itself, so those are not offered.
const offered = computed(() => folderRows(props.folders).filter((row) => !isWithin(row.path, props.folder)));
// One that differs from another folder there is only in its capitals is that folder to the
// board, so it goes into that one and not next to it. Its own name is not another folder:
// its capitals can be changed.
const typed = computed(() => folderIn(inside.value, folderNameFor(name.value)));
const to = computed(
  () => props.folders.find((each) => !isWithin(each, props.folder) && samePlace(each, typed.value)) ?? typed.value,
);
const series = useSeries(props.change);
const shown = computed(() => `${props.folder}/`);
const held = computed(() => filesIn(props.files, props.folder));
const moves = computed(() => (named.value ? folderMoves(props.files, props.folder, to.value) : []));
// What is already where one of its files would land: the board would refuse that file only
// once the ones before it were moved, and leave the folder in two places.
const inTheWay = computed(() => (named.value ? folderMovesOnto(props.files, props.folder, to.value) : []));
const deletions = computed(() => folderDeletions(props.files, props.folder));
const fixed = computed(() => held.value.length - deletions.value.length);
const able = computed(() => session.online && !series.working.value);
const stopped = computed(() => series.outcome.value !== null);
// Nobody knows whether the change that stopped it was made: the board did not answer.
const unknown = computed(() => series.outcome.value?.problem === "unanswered");
const progress = computed(() => ({ made: series.made.value, total: series.total.value }));

async function move(): Promise<void> {
  if (moves.value.length === 0 || inTheWay.value.length > 0) return;
  const from = props.folder;
  const target = to.value;
  await series.run(moves.value);
  // All of it is elsewhere: whoever was looking at it is taken along.
  if (series.outcome.value === null) props.moved(from, target);
}

async function remove(): Promise<void> {
  const gone = props.folder;
  await series.run(deletions.value);
  if (series.outcome.value !== null) return;
  props.removed(gone);
  emit("close");
}
</script>

<template>
  <div class="form form-wide">
    <p v-if="fixed > 0" class="secondary">{{ t("files.folder_fixed", { count: fixed }) }}</p>
    <form v-if="what === 'move'" class="form form-wide" @submit.prevent="move">
      <label class="form-field">
        <span>{{ t("folders.name") }}</span>
        <input
          v-model="name" class="field" type="text" autocapitalize="off" autocomplete="off" spellcheck="false"
          :disabled="!session.online"
        >
      </label>
      <label class="form-field">
        <span>{{ t("folders.inside") }}</span>
        <select v-model="inside" class="field" :disabled="!session.online">
          <option v-for="row in offered" :key="row.path" :value="row.path">{{ folderLabel(row.path) }}</option>
        </select>
        <span>{{ t("files.folder_each", { count: deletions.length }) }}</span>
        <span v-if="moves.length > 0">{{ t("files.folder_scope") }}</span>
      </label>
      <p v-if="inTheWay.length > 0" class="notice notice-warning" role="status">
        <span class="notice-text">{{ t("files.folder_in_the_way", { paths: inTheWay.join(", ") }) }}</span>
      </p>
      <button
        class="button" type="submit" :disabled="!able || moves.length === 0 || inTheWay.length > 0"
        :aria-label="t('editor.save_of', { name: shown })"
      >
        {{ series.working.value ? t("editor.saving") : t("editor.save") }}
      </button>
    </form>

    <div v-else class="confirm">
      <p>{{ t("files.folder_delete_confirm", { name: shown, count: deletions.length }) }}</p>
      <div class="confirm-actions">
        <button class="button button-danger" type="button" :disabled="!able || deletions.length === 0" @click="remove">
          {{ series.working.value ? t("files.deleting") : t("files.delete_of", { name: shown }) }}
        </button>
        <button class="button" type="button" :disabled="series.working.value" @click="emit('close')">
          {{ t("confirm.cancel") }}
        </button>
      </div>
    </div>

    <p v-if="stopped" class="notice notice-warning" role="status">
      <span class="notice-text">
        {{ unknown ? t("files.folder_unknown", progress) : t("files.folder_partial", progress) }}
      </span>
    </p>
    <SaveOutcome :saved="false" :outcome="series.outcome.value" />
  </div>
</template>
