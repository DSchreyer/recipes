<template>
    <header class="plan-head">
        <div class="plan-head__title">
            <h1 class="plan-head__range">{{ rangeLabel }}</h1>
            <p class="plan-head__hint">{{ $t('Meal_Plan') }}</p>
        </div>

        <div class="plan-head__nav">
            <v-btn icon="fa-solid fa-chevron-left" variant="text" density="comfortable"
                   aria-label="vorheriger Zeitraum" @click="shift(-1)"></v-btn>
            <v-btn variant="tonal" size="small" class="plan-head__today" @click="emit('input', new Date())">
                {{ $t('Today') }}
            </v-btn>
            <v-btn icon="fa-solid fa-chevron-right" variant="text" density="comfortable"
                   aria-label="nächster Zeitraum" @click="shift(1)"></v-btn>

            <v-menu v-model="menu" :close-on-content-click="false" location="bottom end">
                <template #activator="{ props: activator }">
                    <v-text-field v-bind="activator" :model-value="germanDate(date)" readonly
                                  prepend-inner-icon="fa-solid fa-calendar-day"
                                  variant="outlined" density="compact" hide-details
                                  class="plan-head__picker"></v-text-field>
                </template>
                <v-date-picker :model-value="date" color="primary" show-adjacent-months
                               @update:model-value="pick"></v-date-picker>
            </v-menu>
        </div>
    </header>
</template>

<script setup lang="ts">

import {computed, ref} from "vue";
import {DateTime} from "luxon";
import {useI18n} from "vue-i18n";

/**
 * A dumb period header: it is told which range is on screen and which date the view is
 * anchored to, and it emits the date the user asked for. It holds no date of its own —
 * the previous version owned a `date` ref that the date picker wrote back into, so the
 * anchor drifted away from the loaded window and entries disappeared from the grid.
 */
const props = defineProps<{
    firstDate: Date,
    lastDate: Date,
    date: Date,
}>()

const emit = defineEmits(['input'])

const {locale} = useI18n()

const menu = ref(false)

/** pick from the calendar, never from a typed string: no locale guessing */
function pick(value: any) {
    if (value instanceof Date) emit('input', value)
    menu.value = false
}

/** the app speaks German; Vuetify's own date field prints 12/03/2026 */
function germanDate(value: any): string {
    const date = value instanceof Date ? value : new Date()
    return DateTime.fromJSDate(date).setLocale('de').toFormat('dd.MM.yyyy')
}

/** the length of the visible range, so prev/next move by a whole screen */
const spanDays = computed(() => {
    const first = DateTime.fromJSDate(props.firstDate)
    const last = DateTime.fromJSDate(props.lastDate)
    if (!first.isValid || !last.isValid) return 7
    return Math.max(Math.round(last.diff(first, 'days').days) + 1, 1)
})

function shift(direction: number) {
    const first = DateTime.fromJSDate(props.firstDate)
    const last = DateTime.fromJSDate(props.lastDate)
    if (!first.isValid || !last.isValid) return
    const target = direction < 0 ? first.minus({days: spanDays.value}) : last.plus({days: 1})
    emit('input', target.toJSDate())
}

/**
 * "30. Nov – 21. Dez 2026" instead of two full dates: the year is said once, and the
 * range reads as a title rather than as a form value.
 */
const rangeLabel = computed(() => {
    // month names follow the interface language, not the browser's default
    const inLocale = locale.value?.slice(0, 2) || 'de'
    const first = DateTime.fromJSDate(props.firstDate).setLocale(inLocale)
    const last = DateTime.fromJSDate(props.lastDate).setLocale(inLocale)
    if (!first.isValid || !last.isValid) return ''
    if (first.hasSame(last, 'year')) {
        return `${first.day}. ${first.monthShort} – ${last.day}. ${last.monthShort} ${last.year}`
    }
    return `${first.day}. ${first.monthShort} ${first.year} – ${last.day}. ${last.monthShort} ${last.year}`
})

</script>

<style scoped>
.plan-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
    padding: .9rem 1.1rem .75rem;
    border-bottom: 1px solid rgba(var(--v-theme-on-surface), .07);
}

.plan-head__range {
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: clamp(1.35rem, 2.4vw, 1.85rem);
    font-weight: 600;
    line-height: 1.05;
    letter-spacing: -.01em;
}

.plan-head__hint {
    margin-top: .15rem;
    font-size: .68rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .45);
}

.plan-head__nav {
    display: flex;
    align-items: center;
    gap: .35rem;
}

.plan-head__today {
    text-transform: none;
    letter-spacing: 0;
}

.plan-head__picker {
    width: 9.5rem;
    margin-left: .35rem;
    cursor: pointer;
}

@media (max-width: 700px) {
    .plan-head {
        gap: .5rem;
        padding: .7rem .6rem .6rem;
    }

    .plan-head__hint {
        display: none;
    }
}
</style>
