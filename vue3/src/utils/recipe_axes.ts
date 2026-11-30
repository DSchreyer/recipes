/**
 * The four things a cook scans a recipe for, taken from the flat keyword tree.
 *
 * Keywords are stored as paths ("Herkunft::Mittelmeer::Italien::Toskana") and the
 * tree is flat, so a recipe carries the shelf, the country and the region as three
 * siblings. For a chip we want one value per axis: strip the axis, drop the shelf
 * segment when a deeper one exists, keep the most specific label.
 *
 * Every value carries the keyword id it came from, so a chip can still link to the
 * search it describes once the raw list is no longer rendered.
 */

export interface AxisChip {
    axis: string
    value: string
    /** the keyword this value was read from */
    id?: number
}

export interface KeywordValue {
    value: string
    id?: number
}

export interface KeywordGroup {
    axis: string
    values: KeywordValue[]
}

interface KeywordLike {
    label?: string
    id?: number
}

const AXES: string[] = ['Herkunft', 'Beilage', 'Hauptzutat', 'Aufwand']

const OTHER = 'Weitere'

interface KeywordPath {
    parts: string[]
    id?: number
}

function paths(keywords?: KeywordLike[] | null): KeywordPath[] {
    if (!keywords) return []
    const out: KeywordPath[] = []
    for (const keyword of keywords) {
        const label = keyword.label
        if (!label) continue
        const parts = label.split('::').filter(s => s.length > 0)
        if (parts.length === 0) continue
        out.push({parts, id: keyword.id})
    }
    return out
}

function pathsUnder(all: KeywordPath[], axis: string): KeywordPath[] {
    return all.filter(p => p.parts[0] === axis && p.parts.length > 1)
}

/** one chip per axis: the most specific value the recipe carries for it */
export function axisChips(keywords?: KeywordLike[] | null): AxisChip[] {
    const all = paths(keywords)
    const chips: AxisChip[] = []
    for (const axis of AXES) {
        const under = pathsUnder(all, axis)
        if (under.length === 0) continue
        // longest path = most specific value (Italien::Toskana beats Italien)
        const deepest = under.reduce((a, b) => (b.parts.length > a.parts.length ? b : a))
        const leaf = deepest.parts[deepest.parts.length - 1]
        chips.push({axis, value: capitalise(leaf), id: deepest.id})
    }
    return chips
}

/**
 * Every keyword, grouped by axis for the expanded view. Anything outside the four
 * cooking axes (Rezepttyp, machine tags like "atlas:…") lands in "Weitere" so no
 * information is silently dropped.
 */
export function groupedKeywords(keywords?: KeywordLike[] | null): KeywordGroup[] {
    const all = paths(keywords)
    const groups: KeywordGroup[] = []

    for (const axis of AXES) {
        const values = uniqueValues(pathsUnder(all, axis).map(p => ({
            value: capitalise(p.parts[p.parts.length - 1]),
            id: p.id,
        })))
        if (values.length > 0) groups.push({axis, values})
    }

    const rest = uniqueValues(all
        .filter(p => !AXES.includes(p.parts[0]))
        .map(p => ({value: readable(p.parts), id: p.id}))
        .filter(v => v.value.length > 0))
    if (rest.length > 0) groups.push({axis: OTHER, values: rest})

    return groups
}

/**
 * "Rezepttyp::Grundlagen" reads better as "Grundlagen"; a namespaced machine tag
 * such as "atlas:bistecca-fiorentina" is shown as it is, lower case — it is a key,
 * not a word, and capitalising it invents a name nobody uses.
 */
function readable(parts: string[]): string {
    const leaf = parts.length > 1 ? parts[parts.length - 1] : parts[0] ?? ''
    return leaf.includes(':') ? leaf : capitalise(leaf)
}

/** same leaf shown twice (two spellings, or a merge that has not run) collapses to one */
function uniqueValues(values: KeywordValue[]): KeywordValue[] {
    const seen = new Map<string, KeywordValue>()
    for (const value of values) {
        const key = value.value.toLocaleLowerCase('de')
        if (!seen.has(key)) seen.set(key, value)
    }
    return [...seen.values()].sort((a, b) => a.value.localeCompare(b.value, 'de'))
}

function capitalise(value: string): string {
    return value.charAt(0).toUpperCase() + value.slice(1)
}
