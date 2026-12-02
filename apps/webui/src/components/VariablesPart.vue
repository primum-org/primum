<script setup lang="ts">
// The variables and the constants of a project, a section for each `.vars` file: a file
// holds them for its folder, so which file one is in says who sees it. Each file has its
// own forms to make a new one. A project without a `.vars` file says where one is made.
import { computed } from "vue";
import { RouterLink } from "vue-router";

import type { ProjectBody } from "@/api/types";
import ConstantForm from "@/components/ConstantForm.vue";
import ValueCreate from "@/components/ValueCreate.vue";
import VariableForm from "@/components/VariableForm.vue";
import { t } from "@/i18n";
import { issuesAt, varsFilesOf } from "@/project";
import type { Change } from "@/saving";

const props = defineProps<{ project: ProjectBody; change: Change }>();

const files = computed(() => varsFilesOf(props.project));

// A form is of its variable or constant, whatever its place in the list: when the one
// before it is deleted it stays as it was, open or not and with what was being typed. Two
// with one id (a file made by hand) are told apart by their place.
function keyOf(all: readonly { id: string; pointer: string }[], one: { id: string; pointer: string }): string {
  const twin = all.some((other) => other.id === one.id && other.pointer !== one.pointer);
  return twin ? one.id + one.pointer : one.id;
}
</script>

<template>
  <div class="part-shown">
    <section v-if="files.length === 0" class="list" aria-labelledby="variables-heading">
      <h2 id="variables-heading">{{ t("editor.variables") }}</h2>
      <p class="secondary">{{ t("values.no_file") }}</p>
      <RouterLink class="link" :to="{ name: 'project', params: { id: project.id, part: 'files' } }">
        {{ t("values.to_files") }}
      </RouterLink>
    </section>
    <section v-for="file in files" :key="file.path" class="list" :aria-label="file.path">
      <h2 class="file-heading">{{ file.path }}</h2>
      <h3>{{ t("editor.variables") }}</h3>
      <p v-if="file.variables.length === 0" class="secondary">{{ t("values.no_variables") }}</p>
      <div class="folds">
        <VariableForm
          v-for="variable in file.variables" :key="keyOf(file.variables, variable)" :variable="variable" :project="project"
          :problems="issuesAt(project.problems, variable.path, variable.pointer)" :change="change"
        />
        <ValueCreate v-if="file.id" what="variable" :file="file.id" :change="change" />
      </div>
      <h3>{{ t("values.constants") }}</h3>
      <p v-if="file.constants.length === 0" class="secondary">{{ t("values.no_constants") }}</p>
      <div class="folds">
        <ConstantForm
          v-for="constant in file.constants" :key="keyOf(file.constants, constant)" :constant="constant" :project="project"
          :problems="issuesAt(project.problems, constant.path, constant.pointer)" :change="change"
        />
        <ValueCreate v-if="file.id" what="constant" :file="file.id" :change="change" />
      </div>
      <p v-if="!file.id" class="secondary">{{ t("values.file_unnamed") }}</p>
    </section>
  </div>
</template>
