<script setup lang="ts">
// A new event or schedule, made where they are listed: its name and the folder its file
// goes in, which is named from that name. It starts as the least there is (an event of the
// phone, a schedule with no times) and is opened to say the rest.
import { computed, reactive, ref } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { createOperation } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{ kind: "event" | "schedule"; change: Change }>();

const draft = reactive({ stem: "", folder: "" });
const { working, saved, outcome, save } = useSaving(props.change);
const named = computed(() => draft.stem.trim() !== "");
const able = computed(() => session.online && !working.value && named.value);
// The one last asked for was made and nothing was typed since.
const fresh = ref(false);

async function submit(): Promise<void> {
  if (!named.value) return;
  await save(createOperation(props.kind, draft.folder, draft.stem));
  if (saved.value) draft.stem = "";
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold fold-new">
    <summary>
      <AppIcon name="u-plus" />
      <span>{{ kind === "event" ? t("automations.new_event") : t("automations.new_schedule") }}</span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
      <label class="form-field">
        <span>{{ t("values.name") }}</span>
        <input v-model="draft.stem" class="field" type="text" autocomplete="off" :disabled="!session.online">
      </label>
      <label class="form-field">
        <span>{{ t("files.folder") }}</span>
        <input
          v-model="draft.folder" class="field" type="text" autocapitalize="off" autocomplete="off"
          spellcheck="false" :disabled="!session.online"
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
