<template>
    <header class="plan-head">
        <div class="plan-head__title">
            <h1 class="plan-head__range">{{ rangeLabel }}</h1>
            <p class="plan-head__hint">{{ $t('Meal_Plan') }}</p>
        </div>

        <div class="plan-head__nav">
            <v-btn icon="fa-solid fa-chevron-left" variant="text" density="comfortable"
                   aria-label="vorheriger Zeitraum" @click="date = props.headerProps.previousFullPeriod"></v-btn>
            <v-btn variant="tonal" size="small" class="plan-head__today" @click="date = new Date()">
                {{ $t('Today') }}
            </v-btn>
            <v-btn icon="fa-solid fa-chevron-right" variant="text" density="comfortable"
                   aria-label="nächster Zeitraum" @click="date = props.headerProps.nextFullPeriod"></v-btn>

            <v-date-input v-model="date" variant="outlined" density="compact" hide-details
                          class="plan-head__picker"></v-date-input>
        </div>
    </header>
</template>

<script setup lang="ts">

import {IHeaderProps} from "vue-simple-calendar/dist/src/IHeaderProps";
import {computed, ref, watch} from "vue";
import {VDateInput} from "vuetify/labs/VDateInput";
import {DateTime} from "luxon";
import {useI18n} from "vue-i18n";

const emit = defineEmits(['input'])

const {locale} = useI18n()

const props = defineProps({
    headerProps: {
        type: Object as () => IHeaderProps,
        required: true,
    },
})

const date = ref(new Date())

/**
 * "30. Nov – 21. Dez 2026" instead of two full dates: the year is said once, and the
 * range reads as a title rather than as a form value.
 */
const rangeLabel = computed(() => {
    // month names follow the interface language, not the browser's default
    const inLocale = locale.value?.slice(0, 2) || 'de'
    const first = DateTime.fromJSDate(props.headerProps?.displayFirstDate).setLocale(inLocale)
    const last = DateTime.fromJSDate(props.headerProps?.displayLastDate).setLocale(inLocale)
    if (!first.isValid || !last.isValid) return ''
    if (first.hasSame(last, 'year')) {
        return `${first.day}. ${first.monthShort} – ${last.day}. ${last.monthShort} ${last.year}`
    }
    return `${first.day}. ${first.monthShort} ${first.year} – ${last.day}. ${last.monthShort} ${last.year}`
})

watch(() => date.value, (newValue, oldValue) => {
    emit('input', newValue)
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
    width: 11.5rem;
    margin-left: .35rem;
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
