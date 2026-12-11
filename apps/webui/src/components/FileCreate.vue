<script setup lang="ts">
// A new, empty file for a project: its kind, its name and the folder it goes in. Its id is
// made here; the board says whether the name can be one.
import { computed, reactive, ref } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { CREATABLE, createOperation, type Kind } from "@/files";
import { kindName } from "@/fileKinds";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{ change: Change }>();

const draft = reactive<{ kind: Kind; stem: string; folder: string }>({ kind: "sequence", stem: "", folder: "" });
const { working, saved, outcome, save } = useSaving(props.change);
const named = computed(() => draft.stem.trim() !== "");
const able = computed(() => session.online && !working.value && named.value);

// The file last asked for was made and nothing was typed since: the form says so until then.
const fresh = ref(false);

async function submit(): Promise<void> {
  if (!named.value) return;
  await save(createOperation(draft.kind, draft.folder, draft.stem));
  // Made: the form is ready for another, in the same folder.
  if (saved.value) draft.stem = "";
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold fold-new">
    <summary>
      <AppIcon name="u-plus" />
      <span>{{ t("files.new") }}</span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
      <label class="form-field">
        <span>{{ t("files.kind") }}</span>
        <select v-model="draft.kind" class="field" :disabled="!session.online">
          <option v-for="kind in CREATABLE" :key="kind" :value="kind">{{ kindName(kind) }}</option>
        </select>
      </label>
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
        <span>{{ t("files.folder_hint") }}</span>
      </label>
      <button class="button" type="submit" :disabled="!able">
        {{ working ? t("files.creating") : t("files.create") }}
      </button>
      <SaveOutcome :saved="fresh" :outcome="outcome" />
    </form>
  </details>
</template>
