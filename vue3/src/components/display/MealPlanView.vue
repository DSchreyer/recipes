<template>
    <v-row class="h-100">
        <v-col class="pb-0">
            <v-card class="h-100" :loading="useMealPlanStore().loading">
                <!-- TODO add hint about CTRL key while drag/drop -->
                <!-- TODO multi selection? date range selection ? -->
                <template v-if="isWeek">
                    <meal-plan-calendar-header :first-date="visibleFirst" :last-date="visibleLast"
                                               :date="calendarDate"
                                               @input="(d: Date) => calendarDate = d"></meal-plan-calendar-header>
                    <meal-plan-week :plans="useMealPlanStore().planList"
                                    :meal-types="mealTypes"
                                    :anchor="calendarDate"
                                    :weeks="useUserPreferenceStore().deviceSettings.mealplan_displayPeriodCount"
                                    :start-day-of-week="useUserPreferenceStore().deviceSettings.mealplan_startingDayOfWeek"
                                    @create="openNewPlan"
                                    @move="movePlan"
                                    @delete="(p: MealPlan) => useMealPlanStore().plans.delete(p.id)"></meal-plan-week>
                </template>

                <calendar-view
                    v-else
                    :class="{'plan--month': useUserPreferenceStore().deviceSettings.mealplan_displayPeriod == 'month'}"
                    :locale="locale"
                    :show-date="calendarDate"
                    :items="planItems"
                    class="theme-default"
                    :item-content-height="calendarItemHeight"
                    :enable-drag-drop="true"
                    @dropOnDate="dropCalendarItemOnDate"
                    :display-period-uom="useUserPreferenceStore().deviceSettings.mealplan_displayPeriod"
                    :display-period-count="useUserPreferenceStore().deviceSettings.mealplan_displayPeriodCount"
                    :starting-day-of-week="useUserPreferenceStore().deviceSettings.mealplan_startingDayOfWeek"
                    :display-week-numbers="useUserPreferenceStore().deviceSettings.mealplan_displayWeekNumbers"
                    :current-period-label="$t('Today')"
                    @click-date="(date : Date, calendarItems: [], windowEvent: any) => { newPlanDialogDefaultItem.fromDate = date; newPlanDialogDefaultItem.toDate = date; newPlanDialog = true }">
                    <template #header="{ headerProps }">
                        <!--                        <calendar-view-header :header-props="headerProps" @input="(d:Date) => calendarDate = d"></calendar-view-header>-->
                        <meal-plan-calendar-header :first-date="headerProps.displayFirstDate"
                                                   :last-date="headerProps.displayLastDate"
                                                   :date="calendarDate"
                                                   @input="(d:Date) => calendarDate = d"></meal-plan-calendar-header>
                    </template>
                    <template #item="{ value, weekStartDate, top }">
                        <meal-plan-calendar-item
                            :item-height="calendarItemHeight"
                            :value="value"
                            :item-top="top"
                            @onDragStart="currentlyDraggedMealplan = value"
                            @delete="(arg: MealPlan) => {useMealPlanStore().plans.delete(arg.id)}"
                            :detailed-items="lgAndUp"
                        ></meal-plan-calendar-item>
                    </template>
                </calendar-view>
            </v-card>


            <model-edit-dialog model="MealPlan" v-model="newPlanDialog" :itemDefaults="newPlanDialogDefaultItem" :close-after-create="false"
                               @create="(arg: any) => useMealPlanStore().plans.set(arg.id, arg)"></model-edit-dialog>
        </v-col>
    </v-row>
</template>


<script setup lang="ts">
import {CalendarView, CalendarViewHeader} from "vue-simple-calendar"
import "vue-simple-calendar/dist/style.css"
import "vue-simple-calendar/dist/css/default.css"

import MealPlanCalendarItem from "@/components/display/MealPlanCalendarItem.vue";
import {IMealPlanCalendarItem, IMealPlanNormalizedCalendarItem} from "@/types/MealPlan";
import {computed, onMounted, ref, watch} from "vue";
import {DateTime, Duration} from "luxon";
import {useDisplay} from "vuetify";
import {useMealPlanStore} from "@/stores/MealPlanStore";
import ModelEditDialog from "@/components/dialogs/ModelEditDialog.vue";
import {MealPlan} from "@/openapi";
import {useUserPreferenceStore} from "@/stores/UserPreferenceStore";
import MealPlanCalendarHeader from "@/components/display/MealPlanCalendarHeader.vue";
import MealPlanWeek from "@/components/display/MealPlanWeek.vue";
import {ApiApi, MealType} from "@/openapi";
import {useI18n} from "vue-i18n";

const {lgAndUp} = useDisplay()
const {locale} = useI18n()

const calendarDate = ref(new Date())

const currentlyDraggedMealplan = ref({} as IMealPlanNormalizedCalendarItem)

const newPlanDialog = ref(false)
const newPlanDialogDefaultItem = ref({} as MealPlan)

/** the space's meal types, in their configured order: the planner's rows */
const mealTypes = ref<MealType[]>([])

const isWeek = computed(() => useUserPreferenceStore().deviceSettings.mealplan_displayPeriod == 'week')

/**
 * The first and last day the planner shows. The header is told this range instead of
 * owning a date of its own, which is what used to let the anchor drift away from the
 * loaded window.
 */
function weekStartOf(date: Date): DateTime {
    const configured = useUserPreferenceStore().deviceSettings.mealplan_startingDayOfWeek
    const startDow = configured === 0 ? 7 : configured
    const anchor = DateTime.fromJSDate(date).startOf('day')
    return anchor.minus({days: (anchor.weekday - startDow + 7) % 7})
}

const visibleFirst = computed(() => {
    const first = weekStartOf(calendarDate.value)
    return first.toJSDate()
})

const visibleLast = computed(() => {
    const weeks = Math.max(useUserPreferenceStore().deviceSettings.mealplan_displayPeriodCount, 1)
    return weekStartOf(calendarDate.value).plus({weeks: weeks, days: -1}).toJSDate()
})

/**
 * computed property that converts array of MealPlan object to
 * array of CalendarItems (format required/extended from vue-simple-calendar)
 */
const planItems = computed(() => {
    let items = [] as IMealPlanCalendarItem[]
    useMealPlanStore().planList.forEach(mp => {
        items.push({
            startDate: mp.fromDate,
            endDate: mp.toDate ? mp.toDate : mp.fromDate,
            id: mp.id,
            mealPlan: mp,
        } as IMealPlanCalendarItem)
    })
    return items
})

/**
 * determine item height (one or two rows) based on how much space is available and how many days are shown
 */
const calendarItemHeight = computed(() => {
    if (lgAndUp.value && useUserPreferenceStore().deviceSettings.mealplan_displayPeriod == 'week') {
        return '3.5rem'
    } else {
        return '1.6rem'
    }
})

/**
 * watch calendar date and load entries accordingly
 */
watch(calendarDate, () => {
    refreshVisiblePeriod(false)
})

onMounted(() => {
    refreshVisiblePeriod(true)
    new ApiApi().apiMealTypeList({pageSize: 100})
        .then(response => mealTypes.value = response.results ?? [])
        .catch(() => mealTypes.value = [])
})

/**
 * refresh data for the currently visible period
 * @param startDateUnknown when the calendar initially loads the date is set to today but the visible period might be larger. If set loads the period day count for the past as well
 */
function refreshVisiblePeriod(_startDateUnknown: boolean) {
    let daysInPeriod = 7
    if (useUserPreferenceStore().deviceSettings.mealplan_displayPeriod == 'month') {
        daysInPeriod = 31
    } else if (useUserPreferenceStore().deviceSettings.mealplan_displayPeriod == 'year') {
        daysInPeriod = 365
    }

    let days = useUserPreferenceStore().deviceSettings.mealplan_displayPeriodCount * daysInPeriod

    // always load the period before the anchor as well: a week or month view starts
    // before the anchor date, and loading only forwards left those days empty
    useMealPlanStore().refreshFromAPI(
        DateTime.fromJSDate(calendarDate.value).minus({days: days}).toJSDate(),
        DateTime.fromJSDate(calendarDate.value).plus({days: days}).toJSDate()
    )
}

/** open the editor for a slot of the planner, already dated and typed */
function openNewPlan(from: Date, mealType: MealType) {
    newPlanDialogDefaultItem.value = {
        fromDate: from,
        toDate: from,
        mealType: mealType,
        servings: 0,
    } as MealPlan
    newPlanDialog.value = true
}

/**
 * Move a plan to another day and meal type. The length of a multi-day plan is kept, so a
 * three-day marinade dropped on Friday still ends on Sunday.
 */
function movePlan(plan: MealPlan, from: Date, mealType: MealType) {
    const start = DateTime.fromJSDate(plan.fromDate).startOf('day')
    const end = DateTime.fromJSDate(plan.toDate ?? plan.fromDate).startOf('day')
    const length = Math.max(Math.round(end.diff(start, 'days').days), 0)

    const newFrom = DateTime.fromJSDate(from)
    const newTo = newFrom.plus({days: length})

    if (plan.mealType?.id === mealType.id && DateTime.fromJSDate(plan.fromDate).equals(newFrom)) {
        return
    }

    plan.fromDate = newFrom.toJSDate()
    plan.toDate = newTo.toJSDate()
    plan.mealType = mealType
    useMealPlanStore().updateObject(plan)
}

/**
 * handle drop event for calendar items on fields
 * @param undefinedItem
 * @param targetDate
 * @param event
 */
function dropCalendarItemOnDate(undefinedItem: IMealPlanNormalizedCalendarItem, targetDate: Date, event: DragEvent) {
    //The item argument (first) is undefined because our custom calendar item cannot manipulate the calendar state so the item is unknown to the calendar (probably fixable by somehow binding state to the item)
    if (currentlyDraggedMealplan.value.originalItem.mealPlan.id != undefined) {
        let mealPlan = useMealPlanStore().plans.get(currentlyDraggedMealplan.value.originalItem.mealPlan.id)
        if (mealPlan != undefined) {
            let fromToDiff = {days: 0}
            if (mealPlan.toDate && mealPlan.toDate > mealPlan.fromDate) {
                fromToDiff = DateTime.fromJSDate(mealPlan.toDate).diff(DateTime.fromJSDate(mealPlan.fromDate), 'days')
            }

            const existingTime = DateTime.fromJSDate(mealPlan.fromDate)
            const newFrom = DateTime.fromJSDate(targetDate).set({
                hour: existingTime.hour, minute: existingTime.minute, second: existingTime.second
            }).toJSDate()
            const newTo = DateTime.fromJSDate(targetDate).plus(fromToDiff).set({
                hour: existingTime.hour, minute: existingTime.minute, second: existingTime.second
            }).toJSDate()

            // create copy of item if control is pressed
            if (event.ctrlKey) {
                let new_entry = Object.assign({}, mealPlan)
                new_entry.fromDate = newFrom
                new_entry.toDate = newTo
                new_entry.addshopping = mealPlan.shopping
                useMealPlanStore().createObject(new_entry)
            } else {
                mealPlan.fromDate = newFrom
                mealPlan.toDate = newTo
                useMealPlanStore().updateObject(mealPlan)
            }
        }
    }
}

</script>


<style scoped>
/*
 * Kitchen language for vue-simple-calendar: cream day cells, hairline grid, the
 * weekday names as micro labels, today's number in the clay tone. The library's own
 * default.css is still imported (it does the layout), these rules only repaint it.
 * The calendar is a child component, so every rule for its internals needs :deep();
 * the plain `.theme-default .cv-item` rules this block used to hold compiled to
 * `…[data-v-…]` and never matched anything.
 */

.theme-default {
    /* the library paints the first of the month magenta (#fcf) */
    --cal-fom-name-bg: transparent;
}

/* header */

.theme-default :deep(.cv-header-days) {
    border: 0;
    background: transparent;
}

.theme-default :deep(.cv-header-day) {
    padding: .55rem .6rem .4rem;
    border: 0;
    background: transparent;
    font-size: .64rem;
    font-weight: 700;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .42);
}

/* grid */

.theme-default :deep(.cv-weeks),
.theme-default :deep(.cv-week) {
    border: 0;
}

.theme-default :deep(.cv-day) {
    border: 0;
    background: rgb(var(--v-theme-surface));
    box-shadow: inset 1px 0 0 rgba(var(--v-theme-on-surface), .07),
    inset 0 1px 0 rgba(var(--v-theme-on-surface), .07);
}

/* In a three-week view every day but one is "outsideOfMonth" — the tint belongs to the
   month view, where it means what it says. */
.theme-default.plan--month :deep(.cv-day.outsideOfMonth) {
    background: color-mix(in srgb, rgb(var(--v-theme-on-surface)) 4%, rgb(var(--v-theme-surface)));
}

/* past days stay as quiet as future ones: a greyed half of the week reads as broken */
.theme-default :deep(.cv-day.past) {
    background: rgb(var(--v-theme-surface));
}

.theme-default :deep(.cv-day:hover) {
    background: color-mix(in srgb, rgb(var(--v-theme-primary)) 4%, rgb(var(--v-theme-surface)));
}

.theme-default :deep(.cv-day.today) {
    background: color-mix(in srgb, rgb(var(--v-theme-primary)) 7%, rgb(var(--v-theme-surface)));
}

.theme-default :deep(.cv-day[aria-selected="true"]) {
    background: color-mix(in srgb, rgb(var(--v-theme-primary)) 12%, rgb(var(--v-theme-surface)));
}

.theme-default :deep(.cv-day-number) {
    padding: .4rem .5rem .1rem;
    font-size: .74rem;
    font-weight: 600;
    color: rgba(var(--v-theme-on-surface), .55);
}

.theme-default :deep(.cv-day.today .cv-day-number) {
    color: rgb(var(--v-theme-primary));
    font-weight: 700;
}

/* "1. Dezember" on the first of a month: a label, not a highlighter */
.theme-default :deep(.cv-fom-name) {
    margin-left: .35rem;
    font-size: .6rem;
    font-weight: 700;
    letter-spacing: .06em;
    text-transform: uppercase;
    color: rgba(var(--v-theme-on-surface), .35);
}

/* week numbers */

.theme-default :deep(.cv-weeknumber) {
    width: 1.9rem;
    border: 0;
    background: transparent;
    color: rgba(var(--v-theme-on-surface), .3);
    font-size: .62rem;
    font-weight: 600;
}

.theme-default :deep(.cv-weeknumber span) {
    margin: 0;
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
}

/* the entry is laid out by MealPlanCalendarItem; the skin lives here because a rule
   for `.cv-item` with the scope attribute always outranks the child's own */
.theme-default :deep(.cv-item) {
    padding: 0;
    border: 0;
    background-color: transparent;
    white-space: normal;
}

.theme-default :deep(.cv-meal) {
    border-radius: 8px;
    background-color: color-mix(in srgb, var(--meal-ink, rgb(var(--v-theme-primary))) 13%, rgb(var(--v-theme-surface)));
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--meal-ink, rgb(var(--v-theme-primary))) 30%, transparent);
    transition: box-shadow .15s ease;
}

.theme-default :deep(.cv-meal:hover) {
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--meal-ink, rgb(var(--v-theme-primary))) 48%, transparent),
    0 6px 14px -10px rgba(60, 40, 25, .6);
}

.theme-default :deep(.cv-item.isHovered.hasUrl) {
    text-decoration: none;
}

/* drag and drop */

.theme-default :deep(.cv-day.draghover) {
    box-shadow: inset 0 0 0 2px rgba(var(--v-theme-primary), .55);
}

.ghost {
    opacity: .45;
}

.isHovered {
    z-index: 2;
}
</style>
