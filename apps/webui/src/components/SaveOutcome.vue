<script setup lang="ts">
// What came of the last change asked from a form, under its button: that it was made, or
// why it was not.
import AppIcon from "@/components/AppIcon.vue";
import IssueList from "@/components/IssueList.vue";
import ProblemNotice from "@/components/ProblemNotice.vue";
import { t } from "@/i18n";
import type { Outcome } from "@/saving";

defineProps<{ saved: boolean; outcome: Outcome | null }>();
</script>

<template>
  <p v-if="saved" class="notice notice-success" role="status">
    <AppIcon name="s-ok" />
    <span class="notice-text">{{ t("editor.saved") }}</span>
  </p>
  <template v-if="outcome">
    <ProblemNotice v-if="outcome.problem" :problem="outcome.problem" />
    <IssueList v-if="outcome.issues.length > 0" :issues="outcome.issues" />
  </template>
</template>
