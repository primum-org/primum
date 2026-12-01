<script setup lang="ts">
// One file of a project, folded until it is opened: its problems, the form that renames or
// moves it (one change: its path) and the button that deletes it, asked for twice since
// nothing is kept of a deleted file. A file no operation can name is shown, and says why
// nothing can be done with it here.
import { computed, nextTick, reactive, ref, watch } from "vue";

import type { IssueBody, ProjectBody } from "@/api/types";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { kindName } from "@/fileKinds";
import { deleteOperation, moveOperation, tidy, usersOf, type FileRead } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  file: FileRead;
  project: ProjectBody;
  // The problems the project has in this file now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive({ stem: props.file.stem, folder: props.file.folder });
const moving = useSaving(props.change);
const deleting = useSaving(props.change);
// Where the file is replaces what the form holds when it changes: after a move made here,
// or one made from another device.
watch(
  () => props.file.path,
  () => Object.assign(draft, { stem: props.file.stem, folder: props.file.folder }),
);

const name = computed(() => props.file.stem + props.file.extension);
const named = computed(() => draft.stem.trim() !== "");
const operation = computed(() => (named.value ? moveOperation(props.file, draft.folder, draft.stem) : null));
// Another folder is other names in sight: said before the move, not only by the problems
// the file has after it.
const leaves = computed(() => tidy(draft.folder) !== props.file.folder);
const busy = computed(() => moving.working.value || deleting.working.value);
const able = computed(() => session.online && !busy.value && operation.value !== null);

// Deleting was asked for once, and waits for the person to say it again.
const confirming = ref(false);
const users = computed(() => (confirming.value ? usersOf(props.project, props.file) : []));
const confirmButton = ref<HTMLButtonElement | null>(null);
const deleteButton = ref<HTMLButtonElement | null>(null);

async function ask(): Promise<void> {
  confirming.value = true;
  await nextTick();
  confirmButton.value?.focus();
}

async function callOff(): Promise<void> {
  confirming.value = false;
  await nextTick();
  deleteButton.value?.focus();
}

async function move(): Promise<void> {
  if (operation.value !== null) await moving.save(operation.value);
}

async function remove(): Promise<void> {
  if (props.file.id === null) return;
  await deleting.save(deleteOperation(props.file.id));
  // Not deleted: the row is still here, and says why under its button.
  confirming.value = false;
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ name }}</span>
      <span class="secondary">{{ kindName(file.kind) }}</span>
      <span v-if="problems.length > 0" class="secondary fold-problems">
        {{ t("editor.problems_count", { count: problems.length }) }}
      </span>
    </summary>
    <div class="form form-wide">
      <IssueList v-if="problems.length > 0" :issues="problems" />
      <p v-if="file.twin" class="secondary">{{ t("files.twin") }}</p>
      <p v-else-if="file.id === null" class="secondary">{{ t("files.unnamed") }}</p>
      <template v-else>
        <form class="form form-wide" @submit.prevent="move">
          <label class="form-field">
            <span>{{ t("files.name") }}</span>
            <input
              v-model="draft.stem" class="field" type="text" autocapitalize="off" autocomplete="off"
              spellcheck="false" :disabled="!session.online"
            >
          </label>
          <label class="form-field">
            <span>{{ t("files.folder") }}</span>
            <input
              v-model="draft.folder" class="field" type="text" list="file-folders" autocapitalize="off"
              autocomplete="off" spellcheck="false" :disabled="!session.online"
            >
            <span v-if="leaves">{{ t("files.folder_scope") }}</span>
          </label>
          <button
            class="button" type="submit" :disabled="!able" :aria-label="t('editor.save_of', { name })"
          >
            {{ moving.working.value ? t("editor.saving") : t("editor.save") }}
          </button>
          <SaveOutcome :saved="moving.saved.value && named && operation === null" :outcome="moving.outcome.value" />
        </form>

        <div v-if="confirming" class="confirm">
          <p>{{ t("files.delete_confirm", { name }) }}</p>
          <template v-if="users.length > 0">
            <p>{{ t("files.delete_used") }}</p>
            <ul class="paths">
              <li v-for="user in users" :key="user">{{ user }}</li>
            </ul>
          </template>
          <div class="confirm-actions">
            <button ref="confirmButton" class="button" type="button" :disabled="!session.online || busy" @click="remove">
              {{ deleting.working.value ? t("files.deleting") : t("files.delete_of", { name }) }}
            </button>
            <button class="button" type="button" :disabled="busy" @click="callOff">
              {{ t("confirm.cancel") }}
            </button>
          </div>
        </div>
        <button
          v-else ref="deleteButton" class="button" type="button" :disabled="!session.online || busy"
          :aria-label="t('files.delete_of', { name })" @click="ask"
        >
          {{ t("files.delete") }}
        </button>
        <SaveOutcome :saved="false" :outcome="deleting.outcome.value" />
      </template>
    </div>
  </details>
</template>
