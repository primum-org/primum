<script setup lang="ts">
import { computed } from "vue";
import { RouterView, useRoute } from "vue-router";

import { api } from "@/api/client";
import AlertStrip from "@/components/AlertStrip.vue";
import AppIcon from "@/components/AppIcon.vue";
import BoardsPanel from "@/components/BoardsPanel.vue";
import ProjectsTree from "@/components/ProjectsTree.vue";
import TabBar from "@/components/TabBar.vue";
import { opened } from "@/board";
import { t } from "@/i18n";
import { command } from "@/session";
import { studioShell } from "@/studio";

const route = useRoute();
// A device that is not paired sees nothing of the board: only where to give its code.
const paired = computed(() => route.name !== undefined && route.name !== "pair");
// In Primum Studio the page is laid out for a desk (decision 0062): the screens' names
// and the panic button in the bar, the boards and the projects of the one shown beside
// the screens. In a browser, on a phone, nothing of it is there.
const shell = studioShell();
if (shell !== null) document.documentElement.classList.add("studio");
// Which board the screens are of is always in sight: an order goes to that one.
const board = opened();
// Never disabled, as on the Control screen: a button that might not answer is no panic button.
const panic = () => command(api.panic());
</script>

<template>
  <header class="bar">
    <AppIcon name="primum-mark-mono" class="icon-logo" />
    <h1 class="logotype">{{ t("app.title") }}</h1>
    <TabBar v-if="shell !== null && paired" />
    <p v-if="shell !== null" class="bar-board">
      {{ t("boards.shown", { name: board?.name ?? t("boards.local") }) }}
      <span v-if="board" class="secondary board-address">{{ board.address }}</span>
    </p>
    <button
      v-if="shell !== null && paired" class="panic bar-panic" type="button"
      aria-describedby="bar-panic-description" :title="t('panic.description')" @click="panic"
    >
      <AppIcon name="i-panic" />
      <span>{{ t("panic.button") }}</span>
    </button>
    <!-- What the button does, for who does not see the bubble a pointer brings. -->
    <p v-if="shell !== null && paired" id="bar-panic-description" class="unseen">{{ t("panic.description") }}</p>
  </header>
  <div class="frame" :class="{ workbench: shell !== null }">
    <aside v-if="shell !== null && paired" class="workbench-side">
      <BoardsPanel :shell="shell" />
      <ProjectsTree />
    </aside>
    <main>
      <AlertStrip v-if="paired" />
      <RouterView />
    </main>
  </div>
  <TabBar v-if="shell === null && paired" />
</template>
