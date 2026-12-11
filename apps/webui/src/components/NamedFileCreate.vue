<script setup lang="ts">
// A new sequence, event or schedule, made where they are listed, in the folder that is
// chosen: its name, from which its file is named. It starts as the least there is (a
// sequence with no clips, an event of the phone, a schedule with no times) and is opened to
// say the rest.
import { computed, ref } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { createOperation } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{ kind: "sequence" | "event" | "schedule"; folder: string; change: Change }>();

const name = ref("");
const { working, saved, outcome, save } = useSaving(props.change);
const named = computed(() => name.value.trim() !== "");
const LABELS = {
  sequence: () => t("sequences.new"),
  event: () => t("automations.new_event"),
  schedule: () => t("automations.new_schedule"),
};
const able = computed(() => session.online && !working.value && named.value);
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

async function submit(): Promise<void> {
  if (!named.value) return;
  await save(createOperation(props.kind, props.folder, name.value));
  if (saved.value) name.value = "";
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold fold-new">
    <summary>
      <AppIcon name="u-plus" />
      <span>{{ LABELS[kind]() }}</span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
      <label class="form-field">
        <span>{{ t("values.name") }}</span>
        <input v-model="name" class="field" type="text" autocomplete="off" :disabled="!session.online">
      </label>
      <button class="button" type="submit" :disabled="!able">
        {{ working ? t("files.creating") : t("files.create") }}
      </button>
      <SaveOutcome :saved="fresh" :outcome="outcome" />
    </form>
  </details>
</template>
