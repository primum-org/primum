<script setup lang="ts">
import { computed } from "vue";
import { RouterView, useRoute } from "vue-router";

import AlertStrip from "@/components/AlertStrip.vue";
import AppIcon from "@/components/AppIcon.vue";
import BoardsPanel from "@/components/BoardsPanel.vue";
import TabBar from "@/components/TabBar.vue";
import { opened } from "@/board";
import { t } from "@/i18n";
import { studioShell } from "@/studio";

const route = useRoute();
// A device that is not paired sees nothing of the board: only where to give its code.
const paired = computed(() => route.name !== undefined && route.name !== "pair");
// In Primum Studio the boards are beside the screens, as connections (decision 0060).
const shell = studioShell();
// Which board the screens are of is always in sight: an order goes to that one.
const board = opened();
</script>

<template>
  <header class="bar">
    <AppIcon name="primum-mark-mono" class="icon-logo" />
    <h1 class="logotype">{{ t("app.title") }}</h1>
    <p v-if="shell !== null" class="bar-board">
      {{ t("boards.shown", { name: board?.name ?? t("boards.local") }) }}
      <span v-if="board" class="secondary board-address">{{ board.address }}</span>
    </p>
  </header>
  <div class="frame" :class="{ workbench: shell !== null }">
    <aside v-if="shell !== null && paired" class="workbench-side">
      <BoardsPanel :shell="shell" />
    </aside>
    <main>
      <AlertStrip v-if="paired" />
      <RouterView />
    </main>
  </div>
  <TabBar v-if="paired" />
</template>
