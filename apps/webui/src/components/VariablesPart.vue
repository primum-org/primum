<script setup lang="ts">
// The variables and the constants of the folder that is chosen: a `.vars` file holds them
// for its folder, so which folder one is in says who sees it. Each list ends with the form
// that makes a new one, which makes the file too where the folder has none. Below them, the
// ones of other folders that this folder sees (the folders above, and what is imported),
// which it does not change.
import { computed } from "vue";

import type { ProjectBody } from "@/api/types";
import { namesSeenIn } from "@/automations";
import ConstantForm from "@/components/ConstantForm.vue";
import InfoHint from "@/components/InfoHint.vue";
import ValueCreate from "@/components/ValueCreate.vue";
import VariableForm from "@/components/VariableForm.vue";
import { folderOf } from "@/files";
import { folderLabel } from "@/folderNames";
import { t } from "@/i18n";
import { issuesAt, varsFilesOf, type VarsFileRead } from "@/project";
import type { Change } from "@/saving";
import { typeName } from "@/valueTypes";
import { seenFromOutside } from "@/variables";

const props = defineProps<{ project: ProjectBody; folder: string; change: Change }>();
const emit = defineEmits<{ choose: [folder: string] }>();

// A folder with no file yet is shown as one with nothing in it: the first thing made in it
// makes the file.
const NOT_MADE: VarsFileRead = { path: "", id: null, variables: [], constants: [] };

const all = computed(() => varsFilesOf(props.project));
const own = computed(() => all.value.filter((file) => folderOf(file.path) === props.folder));
const files = computed(() => (own.value.length === 0 ? [NOT_MADE] : own.value));
const inherited = computed(() => seenFromOutside(props.project, all.value, props.folder, namesSeenIn(props.project, props.folder)));
// A section is of its folder, not of its file: the first thing made in a folder makes the
// file and then is put in it, and the form that asked for both must still be there, with
// what was typed, to say how the second went. Only two files in one folder (made by hand)
// are told apart by their paths.
const sectionKey = (file: VarsFileRead): string => (own.value.length > 1 ? `file/${file.path}` : `folder/${props.folder}`);
const creates = (file: VarsFileRead): boolean => file === NOT_MADE || file.id !== null;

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
    <section v-for="file in files" :key="sectionKey(file)" class="list" :aria-label="file.path || t('editor.part_variables')">
      <!-- Two files in one folder (made by hand) are told apart by their paths. -->
      <h2 :class="{ 'file-heading': own.length > 1 }">{{ own.length > 1 ? file.path : t("editor.part_variables") }}</h2>
      <h3>{{ t("editor.variables") }}</h3>
      <p v-if="file.variables.length === 0" class="secondary">{{ t("values.no_variables") }}</p>
      <div class="folds">
        <VariableForm
          v-for="variable in file.variables" :key="keyOf(file.variables, variable)" :variable="variable" :project="project"
          :problems="issuesAt(project.problems, variable.path, variable.pointer)" :change="change"
        />
        <ValueCreate v-if="creates(file)" what="variable" :file="file.id" :folder="folder" :change="change" />
      </div>
      <h3>{{ t("values.constants") }}</h3>
      <p v-if="file.constants.length === 0" class="secondary">{{ t("values.no_constants") }}</p>
      <div class="folds">
        <ConstantForm
          v-for="constant in file.constants" :key="keyOf(file.constants, constant)" :constant="constant" :project="project"
          :problems="issuesAt(project.problems, constant.path, constant.pointer)" :change="change"
        />
        <ValueCreate v-if="creates(file)" what="constant" :file="file.id" :folder="folder" :change="change" />
      </div>
      <p v-if="!creates(file)" class="secondary">{{ t("values.file_unnamed") }}</p>
    </section>

    <section v-if="inherited.length > 0" class="list inherited" aria-labelledby="inherited-heading">
      <div class="headed">
        <h2 id="inherited-heading">{{ t("folders.inherited") }}</h2>
        <InfoHint :about="t('folders.inherited')" :text="t('folders.inherited_about')" />
      </div>
      <ul>
        <li v-for="each in inherited" :key="each.id" class="row">
          <button
            class="row-link" type="button" :aria-label="t('folders.go_to', { name: each.name, folder: folderLabel(each.folder) })"
            @click="emit('choose', each.folder)"
          >
            <span class="row-name">
              <span>{{ each.name }}</span>
              <span class="secondary">{{ each.constant ? t("values.constant") : typeName(each.type) }}</span>
              <span class="secondary">
                {{ each.imported ? t("folders.imported_from", { folder: folderLabel(each.folder) }) : folderLabel(each.folder) }}
              </span>
            </span>
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>
