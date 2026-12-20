import "@design/fonts/fonts.css";
import "@design/tokens/tokens.css";
import "@/styles/app.css";

import { createApp, watch } from "vue";

import App from "@/App.vue";
import { loadCatalog, pickLanguage, t } from "@/i18n";
import { leave, openChosen } from "@/board";
import { createAppRouter } from "@/router";
import { connect, mustPair } from "@/session";
import { studioShell } from "@/studio";

await loadCatalog(pickLanguage(navigator.languages));
document.title = t("app.title");

// In Primum Studio the screens may be of a board of the network: said before anything asks.
await openChosen(studioShell());

const router = createAppRouter();
// The board may forget this device at any time: the pairing screen takes over when it does.
// A board of the network is left instead, for the local one: it is paired again from the
// list of boards.
watch(mustPair, (must) => {
  if (must && !leave()) void router.replace({ name: "pair" });
});

// Not waited for: a board that does not answer, or answers with an error, is asked again
// behind a screen that says so, never behind a blank page.
void connect();

createApp(App).use(router).mount("#app");
