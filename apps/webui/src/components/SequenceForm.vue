<script setup lang="ts">
// What a sequence says of itself: its name, what it is for, how it stands with the
// others (its priority, the group in which only one runs), and what it does when it ends
// and when it is started while it runs. Saved with one button, as one change.
import { computed, reactive, useId, watch } from "vue";

import InfoHint from "@/components/InfoHint.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ToggleField from "@/components/ToggleField.vue";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { draftOfSequence, sequenceOperation, type SequenceRead } from "@/sequences";
import { session } from "@/session";

const props = defineProps<{ sequence: SequenceRead; change: Change }>();

const draft = reactive(draftOfSequence(props.sequence));
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when what the sequence says of itself
// changes, not when one of its clips does.
watch(
  () => JSON.stringify(draftOfSequence(props.sequence)),
  () => Object.assign(draft, draftOfSequence(props.sequence)),
);

const operation = computed(() => sequenceOperation(props.sequence, draft));
const named = computed(() => draft.name.trim() !== "");
const able = computed(() => session.online && !working.value && named.value && operation.value !== null);

async function submit(): Promise<void> {
  if (named.value && operation.value !== null) await save(operation.value);
}

// A field with help next to its name is tied to that name by id: the icon is beside the
// label, not in it, or the label would be the icon's.
const priorityField = useId();
const groupField = useId();
</script>

<template>
  <form class="form form-wide" @submit.prevent="submit">
    <label class="form-field">
      <span>{{ t("values.name") }}</span>
      <input v-model="draft.name" class="field" type="text" autocomplete="off" :disabled="!session.online">
      <span v-if="!named">{{ t("values.name_needed") }}</span>
    </label>
    <label class="form-field">
      <span>{{ t("editor.description") }}</span>
      <textarea v-model="draft.description" class="field field-long" :disabled="!session.online"></textarea>
    </label>
    <ToggleField v-model="draft.holds" :label="t('sequences.holds')" :disabled="!session.online" />
    <ToggleField v-model="draft.goesOn" :label="t('sequences.goes_on')" :disabled="!session.online" />
    <div class="form-field">
      <span><label :for="priorityField">{{ t("sequences.priority") }}</label><InfoHint :about="t('sequences.priority')" :text="t('sequences.priority_hint')" /></span>
      <input :id="priorityField" v-model="draft.priority" class="field" type="number" step="1" :disabled="!session.online">
    </div>
    <div class="form-field">
      <span><label :for="groupField">{{ t("sequences.group") }}</label><InfoHint :about="t('sequences.group')" :text="t('sequences.group_hint')" /></span>
      <input :id="groupField" v-model="draft.exclusiveGroup" class="field" type="text" autocomplete="off" :disabled="!session.online">
    </div>
    <button class="button" type="submit" :disabled="!able">
      {{ working ? t("editor.saving") : t("editor.save") }}
    </button>
    <SaveOutcome :saved="saved && operation === null" :outcome="outcome" />
  </form>
</template>
