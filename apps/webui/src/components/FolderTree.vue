<script setup lang="ts">
// A folder of a project: its files, then the folders inside it, each one a level in and
// followed by what can be done with the whole of it.
import type { ProjectBody } from "@/api/types";
import FileRow from "@/components/FileRow.vue";
import FolderForm from "@/components/FolderForm.vue";
import type { FileRead, Folder } from "@/files";
import { issuesAt } from "@/project";
import type { Change } from "@/saving";

defineProps<{
  folder: Folder;
  // Every file of the project, for what is done with a whole folder.
  files: readonly FileRead[];
  project: ProjectBody;
  change: Change;
}>();
</script>

<template>
  <div class="folds">
    <!-- By its id where it has one of its own: a file renamed is the same row, and stays open. -->
    <FileRow
      v-for="file in folder.files" :key="file.id ?? file.path" :file="file" :project="project"
      :problems="issuesAt(project.problems, file.path)" :change="change"
    />
    <details v-for="inside in folder.folders" :key="inside.path" class="fold folder" open>
      <summary>
        <span class="row-name">{{ inside.name }}/</span>
      </summary>
      <FolderTree :folder="inside" :files="files" :project="project" :change="change" />
      <FolderForm class="folder-form" :folder="inside" :files="files" :change="change" />
    </details>
  </div>
</template>
