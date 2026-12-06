import type {TandoorPlugin} from "@/types/Plugins.ts";
import {VListItem} from "vuetify/components";
import ChatPage from "./pages/ChatPage.vue";

/**
 * Frontend half of the `chat` plugin.
 *
 * One real Vue route at `/chat`, listed in the drawer **and** in the phone's
 * bottom navigation — a plugin that declares only the drawer has no route at
 * all on a phone, and the kitchen plugin's two Django pages were unreachable
 * that way for weeks.
 *
 * The page talks to `/api/plugins/chat/turn/`: a question in, the answer, the
 * dishes and the trace out. Which tool answered is decided by the model, not
 * here.
 */
export const plugin: TandoorPlugin = {
    name: 'chat',
    basePath: 'chat',
    defaultLocale: Promise.resolve({}),
    localeFiles: import.meta.glob('./locales/*.json'),
    routes: [
        {path: '/chat', component: ChatPage, name: 'KitchenChatPage', meta: {title: 'Küchen-Chat'}},
    ],
    navigationDrawer: [
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-comments',
            title: 'Küchen-Chat',
            to: {name: 'KitchenChatPage', params: {}},
        },
    ],
    bottomNavigation: [
        {
            component: VListItem,
            prependIcon: 'fa-solid fa-comments',
            title: 'Küchen-Chat',
            to: {name: 'KitchenChatPage', params: {}},
        },
    ],
    userNavigation: [],
}
