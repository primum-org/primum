<script setup lang="ts">
// One clip of a sequence, folded until it is opened: when it starts and how long it
// lasts, written in seconds, its action and a value or a name for each parameter of it,
// saved as one change, and the button that deletes it; or, with no clip, the form that
// makes a new one on the element chosen, whose track is made with its first clip. The
// actions and their parameters come from the manifest of the element's type. A clip of
// an element whose actions this screen does not know (a type with no driver here, an
// element the sequence takes as a parameter, any while the board has not said what it
// knows) has its times and its button.
import { computed, reactive, ref, useId, watch } from "vue";

import type { IssueBody, KnownHardware, TakeableName } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import ArgumentField from "@/components/ArgumentField.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import InfoHint from "@/components/InfoHint.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { driverOf, type ElementRead } from "@/hardware";
import { t } from "@/i18n";
import { whatIs } from "@/project";
import { useSaving, type Change } from "@/saving";
import {
  actionOf,
  argumentsToGive,
  clipOperation,
  createClip,
  deleteClip,
  draftOfClip,
  isClipComplete,
  missingArguments,
  msOf,
  secondsOf,
  secondsText,
  withAction,
  type ClipRead,
} from "@/sequences";
import { session } from "@/session";

const props = defineProps<{
  // The clip; null for the form that makes a new one.
  clip: ClipRead | null;
  // The id of the `.sec` file a new one goes in.
  file: string;
  // Every element of the project.
  elements: readonly ElementRead[];
  known: KnownHardware | null;
  // The names an argument may take its value from.
  names: readonly TakeableName[];
  problems: readonly IssueBody[];
  change: Change;
}>();

const driverFor = (element: string) => driverOf(props.known, props.elements.find((each) => each.id === element)?.type ?? "");
// The elements a new clip can be of: the ones whose type has actions.
const commandable = computed(() => props.elements.filter((each) => (driverFor(each.id)?.actions.length ?? 0) > 0));
const draft = reactive(draftOfClip(props.clip));
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when this clip changes, not when
// only its place in its file does.
watch(
  () => (props.clip === null ? "" : whatIs(props.clip)),
  () => Object.assign(draft, draftOfClip(props.clip)),
);
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

const driver = computed(() => driverFor(draft.element));
const action = computed(() => actionOf(driver.value, draft.action));
// A new clip starts with the first action of its element: one is always chosen.
watch(
  driver,
  (manifest) => {
    if (props.clip !== null || manifest === null || action.value !== null) return;
    Object.assign(draft, withAction(draft, manifest.actions[0]?.name ?? ""));
  },
  { immediate: true },
);
// Only an action chosen here starts the arguments again: one that comes from the project
// comes with its own, and so does the clip's own action chosen again after a look at
// another.
const chosenAction = computed({
  get: () => draft.action,
  set: (name) => {
    const own = props.clip !== null && name === props.clip.action ? draftOfClip(props.clip) : null;
    Object.assign(draft, own === null ? withAction(draft, name) : { ...own, start: draft.start, length: draft.length });
  },
});
// The action the clip has when the manifest does not list it: said as it is, not dropped.
const strayAction = computed(() => (draft.action !== "" && driver.value !== null && action.value === null ? draft.action : null));

const had = computed(() => (props.clip !== null && props.clip.action === draft.action ? (props.clip.arguments ?? []) : []));
const lacking = computed(() => (action.value === null ? [] : missingArguments(draft, action.value, had.value)));
const timed = computed(() => draft.start !== "" && draft.length !== "");
const operation = computed(() => {
  if (props.clip === null || !timed.value) return null;
  if (action.value !== null && argumentsToGive(props.clip, draft, action.value).length > 0) return null;
  return clipOperation(props.clip, draft, action.value);
});
const able = computed(() => {
  if (!session.online || working.value) return false;
  return props.clip === null ? action.value !== null && isClipComplete(draft, action.value) : operation.value !== null;
});
const title = computed(() => (props.clip === null ? "" : t("clips.name", { action: props.clip.action, start: secondsText(props.clip.atMs ?? 0) })));

async function submit(): Promise<void> {
  if (props.clip !== null) {
    if (operation.value !== null) await save(operation.value);
    return;
  }
  const create = action.value === null ? null : createClip(props.file, draft, action.value);
  if (create === null) return;
  await save(create);
  // Made: the form is ready for the next one of the same element, where this one ended.
  if (saved.value && draft.start !== "" && draft.length !== "") {
    Object.assign(draft, { ...draftOfClip(null, draft.element), action: draft.action, start: secondsOf(msOf(draft.start) + msOf(draft.length)) });
  }
  fresh.value = saved.value;
}

// The name of each field that has help next to it, alone: the field is named by it, not
// by the whole label, which holds the icon and its bubble too.
const lengthName = useId();
</script>

<template>
  <details class="fold" :class="{ 'fold-new': clip === null }">
    <summary>
      <AppIcon v-if="clip === null" name="u-plus" />
      <template v-if="clip">
        <span class="row-name option-name">{{ clip.action }}</span>
        <span v-if="clip.atMs !== null && clip.durationMs !== null" class="secondary">
          {{ t("clips.when", { start: secondsText(clip.atMs), length: secondsText(clip.durationMs) }) }}
        </span>
        <span v-if="problems.length > 0" class="secondary fold-problems">
          {{ t("editor.problems_count", { count: problems.length }) }}
        </span>
      </template>
      <span v-else>{{ t("clips.new") }}</span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
        <IssueList v-if="problems.length > 0" :issues="problems" />
        <template v-if="!clip">
          <label v-if="commandable.length > 0" class="form-field">
            <span>{{ t("clips.element") }}</span>
            <select v-model="draft.element" class="field" :disabled="!session.online">
              <option value="" disabled>{{ t("clips.element_choose") }}</option>
              <option v-for="each in commandable" :key="each.id" :value="each.id">{{ each.name }}</option>
            </select>
          </label>
          <p v-else-if="known" class="secondary">{{ t("clips.no_elements") }}</p>
        </template>

        <label v-if="driver" class="form-field">
          <span>{{ t("clips.action") }}</span>
          <select v-model="chosenAction" class="field option-name" :disabled="!session.online">
            <option v-if="strayAction !== null" :value="strayAction">{{ t("clips.action_stray", { action: strayAction }) }}</option>
            <option v-for="each in driver.actions" :key="each.name" :value="each.name">{{ each.name }}</option>
          </select>
          <span v-if="clip && draft.action !== clip.action">{{ t("clips.action_changed") }}</span>
        </label>
        <p v-else-if="clip" class="secondary">{{ t("clips.actions_unknown") }}</p>

        <label class="form-field">
          <span>{{ t("clips.start") }}</span>
          <input v-model="draft.start" class="field" type="number" step="any" min="0" inputmode="decimal" :disabled="!session.online">
        </label>
        <label class="form-field">
          <span><span :id="lengthName">{{ t("clips.length") }}</span><InfoHint :about="t('clips.length')" :text="t('clips.length_hint')" /></span>
          <input v-model="draft.length" :aria-labelledby="lengthName" class="field" type="number" step="any" min="0" inputmode="decimal" :disabled="!session.online">
        </label>

        <template v-if="action">
          <ArgumentField
            v-for="parameter in action.parameters" :key="draft.action + parameter.name" :value="draft.values[parameter.name] ?? ''"
            :taken="draft.names[parameter.name] ?? ''" :parameter="parameter"
            :names="names" :lacking="lacking.includes(parameter.name)" :disabled="!session.online"
            @update:value="draft.values[parameter.name] = $event" @update:taken="draft.names[parameter.name] = $event"
          />
        </template>

        <button
          class="button" type="submit" :disabled="!able" :aria-label="clip ? t('editor.save_of', { name: title }) : undefined"
        >
          <template v-if="clip">{{ working ? t("editor.saving") : t("editor.save") }}</template>
          <template v-else>{{ working ? t("files.creating") : t("files.create") }}</template>
        </button>
        <SaveOutcome :saved="clip ? saved && operation === null : fresh" :outcome="outcome" />
      </form>
      <DeleteAsk v-if="clip" :name="title" :operation="deleteClip(clip.id)" :users="() => []" used="" :change="change" :busy="working" />
    </div>
  </details>
</template>
