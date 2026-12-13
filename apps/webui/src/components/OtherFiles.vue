<script setup lang="ts">
// The files of a project no part shows: the ones that are no project file (a sound, a
// note), the ones whose id cannot be read, and the ones that share an id. No operation can
// name them, so nothing is done with them here: each says why.
import { computed } from "vue";

import type { ProjectBody } from "@/api/types";
import InfoHint from "@/components/InfoHint.vue";
import { kindName } from "@/fileKinds";
import { filesOf } from "@/files";
import { t } from "@/i18n";

const props = defineProps<{ project: ProjectBody }>();

const files = computed(() => filesOf(props.project).filter((file) => file.id === null));
</script>

<template>
  <section v-if="files.length > 0" class="list" aria-labelledby="other-files-heading">
    <div class="headed">
      <h2 id="other-files-heading">{{ t("files.other") }}</h2>
      <InfoHint :about="t('files.other')" :text="t('files.other_about')" />
    </div>
    <ul>
      <li v-for="file in files" :key="file.path" class="row row-stacked">
        <span class="row-name">
          <span>{{ file.path }}</span>
          <span class="secondary">{{ kindName(file.kind) }}</span>
        </span>
        <span v-if="file.kind !== null" class="secondary">{{ file.twin ? t("files.twin") : t("files.unnamed") }}</span>
      </li>
    </ul>
  </section>
</template>
