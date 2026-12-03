<template>
    <div class="plan-week" :class="{'plan-week--compact': compact}">
        <!-- desktop: one block per week, days across, meal types down -->
        <section v-for="week in weeks" :key="week.key" v-show="!compact" class="week">
            <div class="week__grid week__grid--head">
                <div class="week__gutter week__gutter--head">{{ week.label }}</div>
                <div v-for="day in week.days" :key="day.key" class="week__day"
                     :class="{'is-today': day.isToday, 'is-weekend': day.isWeekend}">
                    <span class="week__dow">{{ day.dow }}</span>
                    <span class="week__date">{{ day.day }}</span>
                </div>
            </div>
            <div v-for="slot in slots" :key="slot.key" class="week__grid week__grid--row">
                <div class="week__gutter">
                    <span class="week__slot-name">{{ slot.name }}</span>
                    <span class="week__slot-time">{{ slot.time }}</span>
                </div>
                <div v-for="day in week.days" :key="day.key + slot.key" class="week__cell"
                     :class="{'is-over': overKey === day.key + slot.key, 'is-today': day.isToday}"
                     @dragover.prevent="overKey = day.key + slot.key"
                     @dragleave="leave(day.key + slot.key)"
                     @drop.prevent="dropOn(day.date, slot)"
                     @click="emit('create', slotDate(day.date, slot), slot.type)">
                    <meal-plan-entry v-for="plan in entries(day.key, slot.key)" :key="plan.id"
                                     :plan="plan" @dragstart="dragging = plan"
                                     @delete="(p: MealPlan) => emit('delete', p)" @click.stop></meal-plan-entry>
                </div>
            </div>
        </section>

        <!-- phone: a day at a time, meal types stacked -->
        <section v-for="week in weeks" :key="week.key + 'm'" v-show="compact" class="week week--compact">
            <div class="week__label">{{ week.label }}</div>
            <div v-for="day in week.days" :key="day.key + 'm'" class="day" :class="{'is-today': day.isToday}">
                <div class="day__head">
                    <span class="day__dow">{{ day.dow }}</span>
                    <span class="day__date">{{ day.dayLong }}</span>
                </div>
                <div v-for="slot in slots" :key="slot.key + 'm'" class="day__slot"
                     :class="{'is-over': overKey === day.key + slot.key + 'm'}"
                     @dragover.prevent="overKey = day.key + slot.key + 'm'"
                     @dragleave="leave(day.key + slot.key + 'm')"
                     @drop.prevent="dropOn(day.date, slot)"
                     @click="emit('create', slotDate(day.date, slot), slot.type)">
                    <div class="day__slot-label">
                        <span class="week__slot-name">{{ slot.name }}</span>
                        <span class="week__slot-time">{{ slot.time }}</span>
                    </div>
                    <div class="day__slot-body">
                        <meal-plan-entry v-for="plan in entries(day.key, slot.key)" :key="plan.id + 'm'"
                                         :plan="plan" @dragstart="dragging = plan"
                                         @delete="(p: MealPlan) => emit('delete', p)" @click.stop></meal-plan-entry>
                    </div>
                </div>
            </div>
        </section>
    </div>
</template>

<script setup lang="ts">
import {computed, ref} from "vue";
import {DateTime} from "luxon";
import {useDisplay} from "vuetify";
import {useI18n} from "vue-i18n";
import {MealPlan, MealType} from "@/openapi";
import MealPlanEntry from "@/components/display/MealPlanEntry.vue";

/**
 * The week planner: days across, meal types down. Every cell is one slot of one day and
 * accepts a dragged plan, so moving a meal from dinner to lunch is a drop, not an edit.
 */
const props = defineProps<{
    plans: MealPlan[],
    mealTypes: MealType[],
    anchor: Date,
    weeks: number,
    startDayOfWeek: number,
}>()

const emit = defineEmits({
    create: (from: Date, mealType: MealType) => true,
    move: (plan: MealPlan, from: Date, mealType: MealType) => true,
    delete: (plan: MealPlan) => true,
})

const {locale} = useI18n()
const {smAndDown} = useDisplay()

const compact = computed(() => smAndDown.value)
const dragging = ref<MealPlan | null>(null)
const overKey = ref<string | null>(null)

/** slot times used when a meal type has none of its own */
const FALLBACK_TIME: Record<string, string> = {
    'frühstück': '08:00',
    'fruehstueck': '08:00',
    'breakfast': '08:00',
    'mittagessen': '12:00',
    'lunch': '12:00',
    'abendessen': '18:00',
    'dinner': '18:00',
    'snack': '15:00',
}

interface Slot {
    key: string
    name: string
    time: string
    type: MealType
}

function timeOf(type: MealType): string {
    const configured = (type.time ?? '').match(/^(\d{1,2}):(\d{2})/)
    if (configured) return `${configured[1].padStart(2, '0')}:${configured[2]}`
    const name = type.name.toLocaleLowerCase('de')
    for (const key in FALLBACK_TIME) {
        if (name.includes(key)) return FALLBACK_TIME[key]
    }
    return ''
}

/**
 * Every meal type of the space is a row, plus any type that only appears in the loaded
 * plans — otherwise an entry would silently vanish from the planner.
 */
const slots = computed<Slot[]>(() => {
    const known = new Map<string, MealType>()
    props.mealTypes.forEach(t => known.set(String(t.id), t))
    props.plans.forEach(p => {
        if (p.mealType?.id !== undefined && !known.has(String(p.mealType.id))) {
            known.set(String(p.mealType.id), p.mealType)
        }
    })
    const minutes = (type: MealType) => {
        const clock = timeOf(type).match(/^(\d{2}):(\d{2})$/)
        return clock ? Number(clock[1]) * 60 + Number(clock[2]) : Number.MAX_SAFE_INTEGER
    }
    // by the clock, not by the configured order: a 15:00 snack belongs between lunch and
    // dinner, and a meal type without a time falls back to its order
    return [...known.values()]
        .sort((a, b) => minutes(a) - minutes(b) || (a.order ?? 99) - (b.order ?? 99) || a.name.localeCompare(b.name))
        .map(t => ({key: String(t.id), name: t.name, time: timeOf(t), type: t}))
})

/** plans indexed by day and meal type, so a cell lookup is one map read */
const byCell = computed(() => {
    const map = new Map<string, MealPlan[]>()
    const push = (key: string, plan: MealPlan) => {
        const bucket = map.get(key)
        if (bucket) bucket.push(plan)
        else map.set(key, [plan])
    }
    props.plans.forEach(plan => {
        const from = DateTime.fromJSDate(plan.fromDate).startOf('day')
        const to = DateTime.fromJSDate(plan.toDate ?? plan.fromDate).startOf('day')
        const span = Math.min(Math.max(Math.round(to.diff(from, 'days').days), 0), 62)
        const typeKey = String(plan.mealType?.id ?? '')
        for (let i = 0; i <= span; i++) {
            push(from.plus({days: i}).toISODate() + '|' + typeKey, plan)
        }
    })
    return map
})

function entries(dayKey: string, slotKey: string): MealPlan[] {
    return byCell.value.get(dayKey + '|' + slotKey) ?? []
}

const weeks = computed(() => {
    const inLocale = locale.value?.slice(0, 2) || 'de'
    // the preference counts 0 as Sunday; luxon counts 1 as Monday
    const startDow = props.startDayOfWeek === 0 ? 7 : props.startDayOfWeek
    const anchor = DateTime.fromJSDate(props.anchor).startOf('day')
    const back = (anchor.weekday - startDow + 7) % 7
    const firstStart = anchor.minus({days: back})
    const todayKey = DateTime.now().toISODate()

    return Array.from({length: Math.max(props.weeks, 1)}, (_, w) => {
        const start = firstStart.plus({weeks: w})
        return {
            key: start.toISODate() ?? String(w),
            label: `KW ${start.weekNumber}`,
            days: Array.from({length: 7}, (_, d) => {
                const date = start.plus({days: d})
                const key = date.toISODate() ?? ''
                return {
                    key,
                    date: date.toJSDate(),
                    dow: date.setLocale(inLocale).toFormat('ccc'),
                    day: String(date.day),
                    dayLong: date.setLocale(inLocale).toFormat('d. MMM'),
                    isToday: key === todayKey,
                    isWeekend: date.weekday > 5,
                }
            }),
        }
    })
})

/** the day at the slot's own time, so 8:00 really is the breakfast entry */
function slotDate(date: Date, slot: Slot): Date {
    const day = DateTime.fromJSDate(date).startOf('day')
    const clock = slot.time.match(/^(\d{1,2}):(\d{2})/)
    if (!clock) return day.toJSDate()
    return day.set({hour: Number(clock[1]), minute: Number(clock[2]), second: 0, millisecond: 0}).toJSDate()
}

function leave(key: string) {
    if (overKey.value === key) overKey.value = null
}

function dropOn(date: Date, slot: Slot) {
    const plan = dragging.value
    overKey.value = null
    dragging.value = null
    if (!plan) return
    emit('move', plan, slotDate(date, slot), slot.type)
}
</script>

<style scoped>
/*
 * Paper planner: one bordered block per week, hairline cells, the meal type as a spine
 * on the left. The colour of a meal lives in the entry, not in the cell, so a day reads
 * as three quiet rows with a few tinted cards.
 */

.plan-week {
    padding: .75rem 1rem 1rem;
}

/* the phone layout scrolls behind a fixed bottom bar; keep the last slot reachable */
.plan-week--compact {
    padding-bottom: 5.5rem;
}

.week {
    border: 1px solid rgba(var(--v-theme-on-surface), .09);
    border-radius: 14px;
    background: rgb(var(--v-theme-surface));
    overflow: hidden;
}

.week + .week {
    margin-top: .9rem;
}

.week__grid {
    display: grid;
    grid-template-columns: 7.5rem repeat(7, minmax(0, 1fr));
}

.week__grid + .week__grid {
    border-top: 1px solid rgba(var(--v-theme-on-surface), .07);
}

.week__grid--head {
    background: rgba(var(--v-theme-on-surface), .02);
}

.week__gutter {
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: .05rem;
    padding: .45rem .7rem;
    border-right: 1px solid rgba(var(--v-theme-on-surface), .07);
}

.week__gutter--head {
    font-size: .6rem;
    font-weight: 700;
    letter-spacing: .14em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .38);
}

.week__slot-name {
    font-size: .74rem;
    hyphens: none;
    word-break: normal;
    overflow-wrap: normal;
    font-weight: 650;
    color: rgba(var(--v-theme-on-surface), .78);
}

.week__slot-time {
    font-size: .62rem;
    font-variant-numeric: tabular-nums;
    letter-spacing: .04em;
    color: rgba(var(--v-theme-on-surface), .38);
}

.week__day {
    display: flex;
    align-items: baseline;
    gap: .35rem;
    padding: .5rem .6rem;
    border-left: 1px solid rgba(var(--v-theme-on-surface), .05);
}

.week__day.is-weekend {
    background: rgba(var(--v-theme-on-surface), .015);
}

.week__dow {
    font-size: .6rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .4);
}

.week__date {
    font-size: .82rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
}

.week__day.is-today .week__date {
    color: rgb(var(--v-theme-primary));
}

.week__day.is-today .week__dow {
    color: rgb(var(--v-theme-primary));
}

.week__cell {
    display: flex;
    flex-direction: column;
    gap: 3px;
    /* one card is 56 px plus its padding: the row height that holds one, in every week */
    min-height: 4.1rem;
    padding: 4px;
    border-left: 1px solid rgba(var(--v-theme-on-surface), .05);
    cursor: pointer;
    transition: background .12s ease, box-shadow .12s ease;
}

.week__cell.is-today {
    background: rgba(var(--v-theme-primary), .035);
}

.week__cell:hover {
    background: rgba(var(--v-theme-primary), .05);
}

.week__cell.is-over {
    background: rgba(var(--v-theme-primary), .12);
    box-shadow: inset 0 0 0 2px rgba(var(--v-theme-primary), .45);
}

/* phone */

.week--compact {
    padding: .1rem 0 .6rem;
}

.week__label {
    padding: .5rem .7rem .2rem;
    font-size: .6rem;
    font-weight: 700;
    letter-spacing: .14em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .38);
}

.day + .day {
    border-top: 1px solid rgba(var(--v-theme-on-surface), .07);
}

.day__head {
    display: flex;
    align-items: baseline;
    gap: .4rem;
    padding: .5rem .7rem .3rem;
}

.day.is-today .day__head {
    color: rgb(var(--v-theme-primary));
}

.day__dow {
    font-size: .62rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    opacity: .55;
}

.day__date {
    font-size: .84rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
}

.day__slot {
    display: grid;
    grid-template-columns: 5.6rem minmax(0, 1fr);
    gap: .4rem;
    align-items: start;
    padding: .25rem .7rem;
    cursor: pointer;
}

.day__slot.is-over {
    background: rgba(var(--v-theme-primary), .1);
    box-shadow: inset 2px 0 0 rgb(var(--v-theme-primary));
}

.day__slot-label {
    display: flex;
    flex-direction: column;
}

.day__slot-body {
    display: flex;
    flex-direction: column;
    gap: 3px;
    min-height: 1.5rem;
}
</style>
