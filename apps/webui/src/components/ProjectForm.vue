<script setup lang="ts">
// What a project says of itself: its name, what it is for, and the time zone the times of
// its schedules are in. Saved with one button, as one change: made whole, or not at all.
import { computed, reactive, useId, watch } from "vue";

import InfoHint from "@/components/InfoHint.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { t } from "@/i18n";
import { manifestOperation, type ManifestRead } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{ manifest: ManifestRead; change: Change }>();

const draft = reactive<{ -readonly [K in keyof ManifestRead]: ManifestRead[K] }>({ ...props.manifest });
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when what it says of itself changes:
// after a change made here, or one made from another device. The project read again and
// found the same (a variable saved, the connection back) leaves what is being typed alone.
watch(
  () => JSON.stringify(props.manifest),
  () => Object.assign(draft, props.manifest),
);

const operation = computed(() => manifestOperation(props.manifest, draft));
const able = computed(() => session.online && !working.value && operation.value !== null);
// The zones this device knows, offered while typing; the board says whether it knows one.
const zones = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}

// The name of each field that has help next to it, alone: the field is named by it, not
// by the whole label, which holds the icon and its bubble too.
const timeZoneName = useId();
</script>

<template>
  <form class="form form-wide" @submit.prevent="submit">
    <label class="form-field">
      <span>{{ t("editor.name") }}</span>
      <input v-model="draft.name" class="field" type="text" :disabled="!session.online">
    </label>
    <label class="form-field">
      <span>{{ t("editor.description") }}</span>
      <textarea v-model="draft.description" class="field field-long" :disabled="!session.online"></textarea>
    </label>
    <label class="form-field">
      <span><span :id="timeZoneName">{{ t("editor.time_zone") }}</span><InfoHint :about="t('editor.time_zone')" :text="t('editor.time_zone_hint')" /></span>
      <input
        v-model="draft.timeZone"
        :aria-labelledby="timeZoneName" class="field" type="text" list="time-zones" autocapitalize="off"
        autocomplete="off" spellcheck="false" :placeholder="t('editor.time_zone_example')"
        :disabled="!session.online"
      >
    </label>
    <datalist id="time-zones">
      <option v-for="zone in zones" :key="zone" :value="zone"></option>
    </datalist>
    <button class="button" type="submit" :disabled="!able">
      {{ working ? t("editor.saving") : t("editor.save") }}
    </button>
    <SaveOutcome :saved="saved && operation === null" :outcome="outcome" />
  </form>
</template>
