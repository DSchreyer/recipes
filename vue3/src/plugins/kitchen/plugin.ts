import type {TandoorPlugin} from "@/types/Plugins.ts";
import {VListItem} from "vuetify/components";
import {useDjangoUrls} from "@/composables/useDjangoUrls.ts";
import en from "./locales/en.json";
import PlanPage from "./pages/PlanPage.vue";

/**
 * Frontend half of the `kitchen` plugin.
 *
 * Two pieces:
 *
 * - The planner (`pages/PlanPage.vue`) is a real Vue route at `/plan`, listed in
 *   the sidebar as "Woche planen" (`composables/useNavigation.ts`). It talks to
 *   `/api/plugins/kitchen/plan-data/`, which answers with a whole screen of
 *   JSON, so the ranking stays in `recipes/plugins/kitchen/plan.py` and the page
 *   keeps no state of its own beyond what the URL carries.
 * - The picker and the cook history are still Django-rendered pages at
 *   `/api/plugins/kitchen/` and `.../gekocht/`, reached by `<a href>`, the same
 *   shape Tandoor's own Admin entry uses.
 *
 * `useDjangoUrls()` respects a sub-path install, which a bare `/api/...` would
 * not.
 *
 * `defaultLocale` must be a **promise** -- Tandoor calls `.then()` on it at
 * startup (`vue3/src/i18n.ts`); an object throws "defaultLocale.then is not a
 * function" and blanks the whole app.
 */
export const plugin: TandoorPlugin = {
    name: 'kitchen',
    basePath: 'kitchen',
    defaultLocale: Promise.resolve(en),
    localeFiles: import.meta.glob('./locales/*.json'),
    // The planner is a Vue page now, not a link out to the Django template:
    // leaving the app for a page with Tandoor's template chrome was the reason
    // the household never opened it.
    routes: [
        {path: '/plan', component: PlanPage, name: 'KitchenPlanPage', meta: {title: 'Planen'}},
    ],
    navigationDrawer: [
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-utensils',
            title: 'Recipe_Finder',
            href: useDjangoUrls().getDjangoUrl('api/plugins/kitchen/'),
        },
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-clock-rotate-left',
            title: 'Gekocht',
            href: useDjangoUrls().getDjangoUrl('api/plugins/kitchen/gekocht/'),
        },
    ],
    // The drawer is desktop-only, so without this the picker and the cook
    // history have no route at all on a phone.
    bottomNavigation: [
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-utensils',
            title: 'Recipe_Finder',
            href: useDjangoUrls().getDjangoUrl('api/plugins/kitchen/'),
        },
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-clock-rotate-left',
            title: 'Gekocht',
            href: useDjangoUrls().getDjangoUrl('api/plugins/kitchen/gekocht/'),
        },
    ],
    userNavigation: [],
}
