<script setup lang="ts">
// One board of a project, folded until it is opened: its name and its model, saved as one
// change, and the button that deletes it; or, with no board, the form that makes a new one
// in a `.hw` file. The models offered are the ones the board has a profile of; a model it
// has none of is shown as the file writes it. Deleting says which elements are wired to it:
// they would be left with no board.
import { computed, reactive, ref, watch } from "vue";

import type { IssueBody, KnownHardware } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import {
  boardOperation,
  createBoard,
  deleteBoard,
  draftOfBoard,
  isBoardComplete,
  profileOf,
  type BoardRead,
  type ElementRead,
} from "@/hardware";
import { t } from "@/i18n";
import { whatIs } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  // The board; null for the form that makes a new one.
  board: BoardRead | null;
  // The id of the `.hw` file a new one goes in.
  file: string | null;
  known: KnownHardware | null;
  // The elements of the project, to say who is wired to this board.
  elements: readonly ElementRead[];
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive(draftOfBoard(props.board));
const { working, saved, outcome, save } = useSaving(props.change);
watch(
  () => (props.board === null ? "" : whatIs(props.board)),
  () => Object.assign(draft, draftOfBoard(props.board)),
);
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

const models = computed(() => props.known?.boards ?? []);
// A model the board has no profile of stays in the list, as written: choosing nothing
// else leaves it.
const unknownModel = computed(() => draft.model !== "" && profileOf(props.known, draft.model) === null);
const named = computed(() => draft.name.trim() !== "");
const operation = computed(() => (props.board === null || !named.value ? null : boardOperation(props.board, draft)));
const able = computed(() => {
  if (!session.online || working.value) return false;
  return props.board === null ? isBoardComplete(draft) : operation.value !== null;
});
const wired = (): string[] =>
  props.elements.filter((element) => element.board === props.board?.id).map((element) => element.name);

async function submit(): Promise<void> {
  if (props.board !== null) {
    if (operation.value !== null) await save(operation.value);
    return;
  }
  const create = props.file === null ? null : createBoard(props.file, draft);
  if (create === null) return;
  await save(create);
  if (saved.value) Object.assign(draft, draftOfBoard(null));
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold" :class="{ 'fold-new': board === null }">
    <summary>
      <AppIcon v-if="board === null" name="u-plus" />
      <template v-if="board">
        <span class="row-name">{{ board.name }}</span>
        <span class="secondary">{{ profileOf(known, board.model)?.name ?? board.model }}</span>
        <span v-if="problems.length > 0" class="secondary fold-problems">
          {{ t("editor.problems_count", { count: problems.length }) }}
        </span>
      </template>
      <span v-else>{{ t("hardware.new_board") }}</span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
        <IssueList v-if="problems.length > 0" :issues="problems" />
        <label class="form-field">
          <span>{{ t("values.name") }}</span>
          <input v-model="draft.name" class="field" type="text" autocomplete="off" :disabled="!session.online">
          <span v-if="board && !named">{{ t("values.name_needed") }}</span>
        </label>
        <label class="form-field">
          <span>{{ t("hardware.model") }}</span>
          <select v-model="draft.model" class="field" :disabled="!session.online || known === null">
            <option v-if="board === null" value="" disabled>{{ t("hardware.model_choose") }}</option>
            <option v-if="unknownModel" :value="draft.model">{{ draft.model }}</option>
            <option v-for="profile in models" :key="profile.model" :value="profile.model">{{ profile.name }}</option>
          </select>
          <span v-if="known === null">{{ t("hardware.unknown") }}</span>
        </label>
        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="board ? t('editor.save_of', { name: board.name }) : undefined"
        >
          <template v-if="board">{{ working ? t("editor.saving") : t("editor.save") }}</template>
          <template v-else>{{ working ? t("files.creating") : t("files.create") }}</template>
        </button>
        <SaveOutcome :saved="board ? saved && named && operation === null : fresh" :outcome="outcome" />
      </form>
      <DeleteAsk
        v-if="board" :name="board.name" :operation="deleteBoard(board.id)" :users="wired"
        :used="t('hardware.board_delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
