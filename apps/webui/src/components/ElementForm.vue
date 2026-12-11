<script setup lang="ts">
// One element of a project, folded until it is opened: its name, its type, the board and
// the pin it is wired to and the options of its driver, saved as one change, and the
// button that deletes it; or, with no element, the form that makes a new one in a `.hw`
// file. The pins come from the profile of its board and the options from the manifest of
// its type: a pin another element uses, or the board keeps for something, says so and can
// still be chosen, since the project is who says a problem (decision 0044). What the file
// wrote by hand and no list offers is shown as it is, and what it lacks keeps nothing else
// from being changed. An element
// this screen does not rewire (an I2C device, a type with no driver here, any while the
// board has not said what it knows) has its name, its board and its button.
import { computed, reactive, ref, watch } from "vue";

import type { IssueBody, KnownHardware, ProjectBody } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import DeleteAsk from "@/components/DeleteAsk.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ToggleField from "@/components/ToggleField.vue";
import { elementTypeName, reservedName } from "@/elementTypes";
import type { DriverParameter } from "@/generated/formats";
import {
  createElement,
  deleteElement,
  draftOfElement,
  driverOf,
  elementOperation,
  headerPinOf,
  holdersOf,
  isElementComplete,
  isOfAnotherKind,
  isPinType,
  isRequired,
  isStrayChoice,
  limitsOf,
  missingOptions,
  offeredTypes,
  optionsToGive,
  pinChoices,
  plainElementOperation,
  profileOf,
  retypedElement,
  type BoardRead,
  type ElementRead,
  type PinChoice,
} from "@/hardware";
import { t } from "@/i18n";
import { whatIs } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  // The element; null for the form that makes a new one.
  element: ElementRead | null;
  // The id of the `.hw` file a new one goes in.
  file: string | null;
  project: ProjectBody;
  known: KnownHardware | null;
  // Every board and element of the project: an element may be wired to a board of another file.
  boards: readonly BoardRead[];
  elements: readonly ElementRead[];
  problems: readonly IssueBody[];
  change: Change;
}>();

const types = computed(() => offeredTypes(props.known));
const starting = (): ReturnType<typeof draftOfElement> => draftOfElement(props.element, types.value[0] ?? "");
const draft = reactive(starting());
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when this element changes, not when
// only its place in its file does.
watch(
  () => (props.element === null ? "" : whatIs(props.element)),
  () => Object.assign(draft, starting()),
);
// A new one waits for the board to say which types it has a driver for.
watch(types, (offered) => {
  if (props.element === null && draft.type === "") draft.type = offered[0] ?? "";
});
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

const driver = computed(() => driverOf(props.known, draft.type));
// An option the form has nothing for is one not given (""), so that its field shows so:
// a list with nothing chosen would show no word at all. It adds no value of its own.
watch(
  [driver, () => draft.options],
  ([manifest, options]) => {
    for (const parameter of manifest?.config ?? []) options[parameter.name] ??= "";
  },
  { immediate: true },
);
// Whether this form rewires: the type is one wired to a pin and the board has its driver.
const wiring = computed(() => isPinType(draft.type) && driver.value !== null);
// Only a type chosen here starts the options again: one that comes from the project comes
// with its own.
const chosenType = computed({
  get: () => draft.type,
  set: (type) => Object.assign(draft, retypedElement(draft, type)),
});
const board = computed(() => props.boards.find((each) => each.id === draft.board) ?? null);
const profile = computed(() => (board.value === null ? null : profileOf(props.known, board.value.model)));
const others = computed(() =>
  props.elements.filter((each) => each.board === draft.board && each.id !== props.element?.id),
);
const pins = computed(() => (profile.value === null ? [] : pinChoices(profile.value, draft.type, others.value)));
// The pin the form holds when the board does not offer it: said as it is, not dropped.
const strayPin = computed(() =>
  typeof draft.pin === "number" && !pins.value.some((pin) => pin.gpio === draft.pin) ? draft.pin : null,
);
const chosenPin = computed(() => pins.value.find((pin) => pin.gpio === draft.pin) ?? null);
const named = computed(() => draft.name.trim() !== "");

// Where the element is wired now, for its row: its GPIO, and the pin of the header when
// the profile of its board says which.
const placed = computed(() => {
  const gpio = props.element?.pin ?? null;
  if (gpio === null) return "";
  const model = props.boards.find((each) => each.id === props.element?.board)?.model ?? "";
  const known = profileOf(props.known, model);
  const physical = known === null ? null : headerPinOf(known, gpio);
  return physical === null ? t("hardware.gpio", { gpio }) : t("hardware.pin", { gpio, physical });
});

function pinLabel(pin: PinChoice): string {
  const place = t("hardware.pin", { gpio: pin.gpio, physical: pin.physical });
  if (pin.takenBy.length > 0) return t("hardware.pin_taken", { pin: place });
  if (pin.channelWith.length > 0) return t("hardware.pin_channel", { pin: place });
  if (pin.reserved !== null) return t("hardware.pin_reserved", { pin: place });
  return pin.bus === null ? place : t("hardware.pin_bus", { pin: place, bus: pin.bus });
}

function hintOf(parameter: DriverParameter): string {
  const { min, max } = limitsOf(parameter, draft.type, profile.value);
  const range = min !== null && max !== null ? t("hardware.option_range", { min, max }) : "";
  const standing = parameter.default === undefined ? "" : t("hardware.option_default", { value: String(parameter.default) });
  return [range, standing].filter((part) => part !== "").join(" ");
}

const operation = computed(() => {
  if (props.element === null || !named.value) return null;
  if (!wiring.value || driver.value === null) return plainElementOperation(props.element, draft);
  if (optionsToGive(props.element, draft, driver.value).length > 0) return null;
  return elementOperation(props.element, draft, driver.value);
});
// The options the driver needs that the form does not give: each says so under its field.
const lacking = computed(() => {
  if (driver.value === null) return [];
  const had = props.element !== null && props.element.type === draft.type ? (props.element.config ?? []) : [];
  return missingOptions(draft, driver.value, had);
});
const complete = computed(() => driver.value !== null && wiring.value && isElementComplete(draft, driver.value));
const able = computed(() => {
  if (!session.online || working.value) return false;
  return props.element === null ? complete.value : operation.value !== null;
});
const holders = (): string[] => (props.element === null ? [] : holdersOf(props.project, props.element.path, props.element.id));

async function submit(): Promise<void> {
  if (props.element !== null) {
    if (operation.value !== null) await save(operation.value);
    return;
  }
  const create = props.file === null || driver.value === null ? null : createElement(props.file, draft, driver.value);
  if (create === null) return;
  await save(create);
  // Made: the form is ready for another of the same type on the same board.
  if (saved.value) Object.assign(draft, { ...starting(), type: draft.type, board: draft.board });
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold" :class="{ 'fold-new': element === null }">
    <summary>
      <AppIcon v-if="element === null" name="u-plus" />
      <template v-if="element">
        <span class="row-name">{{ element.name }}</span>
        <span class="secondary">{{ elementTypeName(element.type) }}</span>
        <span v-if="placed" class="secondary">{{ placed }}</span>
        <span v-if="problems.length > 0" class="secondary fold-problems">
          {{ t("editor.problems_count", { count: problems.length }) }}
        </span>
      </template>
      <span v-else>{{ t("hardware.new_element") }}</span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
        <IssueList v-if="problems.length > 0" :issues="problems" />
        <label class="form-field">
          <span>{{ t("values.name") }}</span>
          <input v-model="draft.name" class="field" type="text" autocomplete="off" :disabled="!session.online">
          <span v-if="element && !named">{{ t("values.name_needed") }}</span>
        </label>

        <label v-if="wiring" class="form-field">
          <span>{{ t("values.type") }}</span>
          <select v-model="chosenType" class="field" :disabled="!session.online">
            <option v-for="type in types" :key="type" :value="type">{{ elementTypeName(type) }}</option>
          </select>
          <span v-if="element && draft.type !== element.type">{{ t("hardware.type_changed") }}</span>
        </label>
        <p v-else-if="known === null" class="secondary">{{ t("hardware.unknown") }}</p>
        <p v-else-if="element" class="secondary">{{ t("hardware.not_rewired") }}</p>

        <label class="form-field">
          <span>{{ t("hardware.board") }}</span>
          <select v-model="draft.board" class="field" :disabled="!session.online">
            <option value="" disabled>{{ t("hardware.board_choose") }}</option>
            <option v-for="each in boards" :key="each.id" :value="each.id">{{ each.name }}</option>
          </select>
        </label>

        <template v-if="wiring && driver">
          <label v-if="profile" class="form-field">
            <span>{{ t("hardware.pin_label") }}</span>
            <select v-model="draft.pin" class="field" :disabled="!session.online">
              <option value="" disabled>{{ t("hardware.pin_choose") }}</option>
              <option v-if="strayPin !== null" :value="strayPin">{{ t("hardware.pin_stray", { gpio: strayPin }) }}</option>
              <option v-for="pin in pins" :key="pin.gpio" :value="pin.gpio">{{ pinLabel(pin) }}</option>
            </select>
            <span v-if="chosenPin && chosenPin.takenBy.length > 0">
              {{ t("hardware.pin_taken_by", { names: chosenPin.takenBy.join(", ") }) }}
            </span>
            <span v-if="chosenPin && chosenPin.channelWith.length > 0">
              {{ t("hardware.pin_channel_with", { names: chosenPin.channelWith.join(", ") }) }}
            </span>
            <span v-if="chosenPin && chosenPin.reserved !== null">
              {{ t("hardware.pin_reserved_for", { reason: reservedName(chosenPin.reserved) }) }}
            </span>
            <span v-if="chosenPin && chosenPin.bus !== null">{{ t("hardware.pin_bus_of", { bus: chosenPin.bus }) }}</span>
          </label>
          <label v-else class="form-field">
            <span>{{ t("hardware.gpio_number") }}</span>
            <input v-model="draft.pin" class="field" type="number" step="1" min="0" :disabled="!session.online">
            <span>{{ board ? t("hardware.no_profile") : t("hardware.board_first") }}</span>
          </label>

          <ToggleField
            v-if="draft.type !== 'pwm_output'" v-model="draft.activeLow" :label="t('hardware.active_low')"
            :disabled="!session.online"
          />

          <label v-for="parameter in driver.config" :key="draft.type + parameter.name" class="form-field">
            <span class="option-name">{{ parameter.name }}</span>
            <select
              v-if="parameter.choices || parameter.type === 'boolean'" v-model="draft.options[parameter.name]"
              class="field" :disabled="!session.online"
            >
              <option value="" :disabled="isRequired(parameter)">
                {{ isRequired(parameter) ? t("hardware.option_choose") : t("hardware.option_unset") }}
              </option>
              <option v-if="isStrayChoice(parameter, draft.options[parameter.name])" :value="draft.options[parameter.name]">
                {{ t("hardware.option_stray", { value: String(draft.options[parameter.name]) }) }}
              </option>
              <template v-if="parameter.choices">
                <option v-for="choice in parameter.choices" :key="choice" :value="choice">{{ choice }}</option>
              </template>
              <template v-else>
                <option :value="true">{{ t("variable.true") }}</option>
                <option :value="false">{{ t("variable.false") }}</option>
              </template>
            </select>
            <input
              v-else-if="parameter.type === 'text'" v-model="draft.options[parameter.name]" class="field" type="text"
              :disabled="!session.online"
            >
            <input
              v-else v-model="draft.options[parameter.name]" class="field" type="number" step="any"
              :placeholder="parameter.default === undefined ? undefined : String(parameter.default)"
              :disabled="!session.online"
            >
            <span v-if="hintOf(parameter)">{{ hintOf(parameter) }}</span>
            <span v-if="lacking.includes(parameter.name)">{{ t("hardware.option_needed") }}</span>
            <span v-if="isOfAnotherKind(parameter, draft.options[parameter.name])">{{ t("hardware.option_not_number") }}</span>
          </label>
        </template>

        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="element ? t('editor.save_of', { name: element.name }) : undefined"
        >
          <template v-if="element">{{ working ? t("editor.saving") : t("editor.save") }}</template>
          <template v-else>{{ working ? t("files.creating") : t("files.create") }}</template>
        </button>
        <SaveOutcome :saved="element ? saved && named && operation === null : fresh" :outcome="outcome" />
      </form>
      <DeleteAsk
        v-if="element" :name="element.name" :operation="deleteElement(element.id)" :users="holders"
        :used="t('hardware.element_delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
