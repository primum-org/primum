<script setup lang="ts">
// What is done with a whole folder: renamed (its name), moved (the folder it is inside,
// chosen among the ones there are) or deleted. Its name is one name: a bar typed in it is
// no folder inside another. Each is one change of the project, of every file of the folder
// or of none: what the project refuses is said, and the folder is as it was.
import { computed, ref } from "vue";

import SaveOutcome from "@/components/SaveOutcome.vue";
import { filesIn, folderIn, folderNameFor, folderOf, folderRows, isWithin, type FileRead } from "@/files";
import { folderLabel } from "@/folderNames";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  folder: string;
  what: "move" | "delete";
  // Every file of the project: the ones inside this folder are counted from them.
  files: readonly FileRead[];
  // Every folder there is: the ones this one can be put inside are taken from them.
  folders: readonly string[];
  change: Change;
  // Told once it is elsewhere. Not an event: by then the folder is gone, and this form
  // with it, and what is gone emits nothing.
  moved: (from: string, to: string) => void;
  // Told once it is deleted, for the same reason.
  removed: (folder: string) => void;
}>();
const emit = defineEmits<{ close: [] }>();

const name = ref(props.folder.slice(props.folder.lastIndexOf("/") + 1));
const inside = ref(folderOf(props.folder));
const named = computed(() => folderNameFor(name.value) !== "");
// Where it would be: no folder is put inside itself, so those are not offered.
const offered = computed(() => folderRows(props.folders).filter((row) => !isWithin(row.path, props.folder)));
const to = computed(() => folderIn(inside.value, folderNameFor(name.value)));
const { working, outcome, save } = useSaving(props.change);
const shown = computed(() => `${props.folder}/`);
const held = computed(() => filesIn(props.files, props.folder));
const moves = computed(() => named.value && to.value !== props.folder);
const able = computed(() => session.online && !working.value);

async function move(): Promise<void> {
  if (!moves.value) return;
  const from = props.folder;
  const target = to.value;
  await save({ op: "move_folder", folder: from, path: target });
  // It is elsewhere: whoever was looking at it is taken along.
  if (outcome.value === null) props.moved(from, target);
}

async function remove(): Promise<void> {
  const gone = props.folder;
  await save({ op: "delete_folder", folder: gone });
  if (outcome.value !== null) return;
  props.removed(gone);
  emit("close");
}
</script>

<template>
  <div class="form form-wide">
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
        <span v-if="moves">{{ t("files.folder_scope") }}</span>
      </label>
      <button class="button" type="submit" :disabled="!able || !moves" :aria-label="t('editor.save_of', { name: shown })">
        {{ working ? t("editor.saving") : t("editor.save") }}
      </button>
    </form>

    <div v-else class="confirm">
      <p>{{ t("files.folder_delete_confirm", { name: shown, count: held.length }) }}</p>
      <div class="confirm-actions">
        <button class="button button-danger" type="button" :disabled="!able" @click="remove">
          {{ working ? t("files.deleting") : t("files.delete_of", { name: shown }) }}
        </button>
        <button class="button" type="button" :disabled="working" @click="emit('close')">
          {{ t("confirm.cancel") }}
        </button>
      </div>
    </div>

    <SaveOutcome :saved="false" :outcome="outcome" />
  </div>
</template>
