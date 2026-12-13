<script setup lang="ts">
// The folder of a project whose things the parts show, chosen above them: the folders as
// a tree, each with what can be done with it (a new one inside, renamed or moved, deleted).
// A project has no folders of its own: a new one is only a place to put things until
// something is made in it, and is forgotten if nothing is.
import { computed, ref, useId } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import FolderForm from "@/components/FolderForm.vue";
import InfoHint from "@/components/InfoHint.vue";
import { filesIn, folderIn, folderNameFor, folderRows, holdsFolders, ROOT, samePlace, type FileRead, type FolderRow } from "@/files";
import { folderLabel } from "@/folderNames";
import { t } from "@/i18n";
import type { Change } from "@/saving";

const props = defineProps<{
  // Every file of the project, every folder there is to choose and the one chosen.
  files: readonly FileRead[];
  folders: readonly string[];
  folder: string;
  change: Change;
}>();
const emit = defineEmits<{ choose: [folder: string]; add: [folder: string]; drop: [folder: string]; moved: [from: string, to: string] }>();

type Doing = "add" | "move" | "delete";

const rows = computed(() => folderRows(props.folders));
const open = ref(false);
// What is being done with which folder: one at a time, under its row.
const doing = ref<{ path: string; what: Doing } | null>(null);
const added = ref("");

const nameOf = (row: FolderRow): string => (row.path === ROOT ? t("folders.project") : row.name);
const isEmpty = (path: string): boolean => path !== ROOT && filesIn(props.files, path).length === 0;
const isDoing = (path: string, what: Doing): boolean => doing.value?.path === path && doing.value.what === what;

function choose(path: string): void {
  emit("choose", path);
  open.value = false;
  doing.value = null;
}

function toggle(path: string, what: Doing): void {
  doing.value = isDoing(path, what) ? null : { path, what };
  added.value = "";
}

function add(inside: string): void {
  const name = folderNameFor(added.value);
  if (name === "") return;
  const path = folderIn(inside, name);
  // One that differs from a folder there is only in its capitals is that folder to the
  // board: a second row for it would be a place that is not there.
  const there = props.folders.find((each) => samePlace(each, path));
  if (there === undefined) emit("add", path);
  choose(there ?? path);
}

function moved(from: string, to: string): void {
  emit("moved", from, to);
  doing.value = null;
}

// The new folders inside a folder that was deleted are forgotten with it, as with one
// that had nothing in it.
function removed(folder: string): void {
  emit("drop", folder);
  doing.value = null;
}

// The name of each field that has help next to it, alone: the field is named by it, not
// by the whole label, which holds the icon and its bubble too.
const newName = useId();
</script>

<template>
  <details class="fold chooser" :open="open" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>
      <span class="secondary">{{ t("folders.folder") }}</span>
      <span class="row-name">{{ folderLabel(folder) }}</span>
    </summary>
    <ul class="chooser-tree" :aria-label="t('folders.all')">
      <li v-for="row in rows" :key="row.path" :style="{ '--depth': row.depth }">
        <div class="chooser-row">
          <button
            class="chooser-pick" type="button" :aria-current="row.path === folder ? 'true' : undefined"
            @click="choose(row.path)"
          >
            <span class="row-name">{{ nameOf(row) }}</span>
            <span v-if="isEmpty(row.path)" class="secondary">{{ t("folders.empty") }}</span>
          </button>
          <button
            v-if="holdsFolders(row.path)" class="icon-button" type="button" :aria-label="t('folders.add_in', { name: nameOf(row) })"
            :title="t('folders.add_in', { name: nameOf(row) })" :aria-expanded="isDoing(row.path, 'add')"
            @click="toggle(row.path, 'add')"
          >
            <AppIcon name="u-plus" />
          </button>
          <template v-if="row.path !== ROOT">
            <button
              v-if="!isEmpty(row.path)" class="icon-button" type="button"
              :aria-label="t('folders.move', { name: row.name })" :title="t('folders.move', { name: row.name })"
              :aria-expanded="isDoing(row.path, 'move')" @click="toggle(row.path, 'move')"
            >
              <AppIcon name="u-more" />
            </button>
            <button
              v-if="isEmpty(row.path)" class="icon-button icon-button-danger" type="button"
              :aria-label="t('files.delete_of', { name: row.name })" :title="t('files.delete_of', { name: row.name })"
              @click="emit('drop', row.path)"
            >
              <AppIcon name="u-x" />
            </button>
            <button
              v-else class="icon-button icon-button-danger" type="button"
              :aria-label="t('files.delete_of', { name: row.name })" :title="t('files.delete_of', { name: row.name })"
              :aria-expanded="isDoing(row.path, 'delete')" @click="toggle(row.path, 'delete')"
            >
              <AppIcon name="u-x" />
            </button>
          </template>
        </div>
        <form v-if="isDoing(row.path, 'add')" class="form form-wide chooser-doing" @submit.prevent="add(row.path)">
          <label class="form-field">
            <span><span :id="newName">{{ t("folders.new_name") }}</span><InfoHint :about="t('folders.new_name')" :text="t('folders.new_hint')" /></span>
            <input
              v-model="added"
              :aria-labelledby="newName" class="field" type="text" autocapitalize="off" autocomplete="off" spellcheck="false"
            >
          </label>
          <button class="button" type="submit" :disabled="folderNameFor(added) === ''">{{ t("folders.add") }}</button>
        </form>
        <FolderForm
          v-if="isDoing(row.path, 'move') || isDoing(row.path, 'delete')" :key="doing?.what ?? ''" class="chooser-doing"
          :folder="row.path" :what="isDoing(row.path, 'move') ? 'move' : 'delete'" :files="files" :folders="folders" :change="change"
          :moved="moved" :removed="removed" @close="doing = null"
        />
      </li>
    </ul>
  </details>
</template>
