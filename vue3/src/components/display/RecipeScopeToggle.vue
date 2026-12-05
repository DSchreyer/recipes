<template>
    <!-- The library carries two kinds of page: the dish you cook tonight and the
         technique sheet behind it (Gefrieren, Salzen, Fonds …). The house reads the
         first and occasionally needs the second, so the shelf starts without them and
         says so here. Same setting on Heute and Suchen — one flip for the household. -->
    <v-btn-toggle :model-value="scope"
                  @update:model-value="setScope"
                  density="compact"
                  variant="outlined"
                  divided
                  mandatory
                  class="scope-toggle"
                  :aria-label="showBasics ? 'Zeigt alles, auch die Grundlagen' : 'Zeigt nur die Rezepte'">
        <v-btn value="dishes" size="small" class="scope-toggle__btn"
               title="Nur die eigentlichen Rezepte">Rezepte</v-btn>
        <v-btn value="all" size="small" class="scope-toggle__btn"
               title="Auch Grundlagen: Gefrieren, Salzen, Fonds, Teige …">Alles</v-btn>
    </v-btn-toggle>
</template>

<script setup lang="ts">
import {computed} from "vue"
import {useUserPreferenceStore} from "@/stores/UserPreferenceStore"

const prefs = useUserPreferenceStore()

/** on: the technique and pantry sheets are part of the shelf */
const showBasics = computed(() => prefs.deviceSettings.library_showBasics)

const scope = computed(() => (showBasics.value ? 'all' : 'dishes'))

function setScope(value: 'all' | 'dishes' | null) {
    if (value == null) { return }
    // mergeDefaults hands an older device the default; the write persists per device
    prefs.deviceSettings.library_showBasics = value === 'all'
}
</script>

<style scoped>
.scope-toggle {
    flex: none;
}

.scope-toggle__btn {
    text-transform: none;
    letter-spacing: 0;
    font-size: .78rem;
    min-width: 3.4rem;
    height: 30px;
    padding: 0 .6rem;
}
</style>
