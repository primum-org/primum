<script setup lang="ts">
// The files of a project, as the tree their folders make, and the form that makes a new
// one. A file is created, renamed, moved and deleted with operations, as everything of a
// project is changed; a folder is there while a file is inside it.
import { computed } from "vue";

import type { ProjectBody } from "@/api/types";
import FileCreate from "@/components/FileCreate.vue";
import FolderTree from "@/components/FolderTree.vue";
import { filesOf, foldersOf, treeOf } from "@/files";
import { t } from "@/i18n";
import type { Change } from "@/saving";

const props = defineProps<{ project: ProjectBody; change: Change }>();

const files = computed(() => filesOf(props.project));
const folders = computed(() => foldersOf(files.value));
const tree = computed(() => treeOf(files.value));
</script>

<template>
  <section class="list" aria-labelledby="files-heading">
    <h2 id="files-heading">{{ t("files.heading") }}</h2>
    <p v-if="files.length === 0" class="secondary">{{ t("files.none") }}</p>
    <FolderTree v-else :folder="tree" :files="files" :project="project" :change="change" />
    <FileCreate :change="change" />
    <!-- The folders there are, offered while one is typed in any form of this section. -->
    <datalist id="file-folders">
      <option v-for="folder in folders" :key="folder" :value="folder"></option>
    </datalist>
  </section>
</template>
