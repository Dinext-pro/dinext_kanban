<template>
  <section
    ref="columnRootRef"
    class="kanban-column"
    :class="columnClasses"
    role="region"
    :aria-label="columnAriaLabel"
    :data-column-value="column.column_name"
    :style="getColumnStyle(column.indicator)"
    @dblclick="onColumnDblclick"
    @pointerenter="onColumnPointerEnter"
    @pointerleave="onColumnPointerLeave"
    @dragenter="onColumnDragEnter"
    @dragleave="onColumnDragLeave"
  >
    <div
      v-if="showForbiddenOverlay"
      class="kanban-column-drop-overlay"
      aria-hidden="true"
    >
      <span class="kanban-column-drop-overlay__mark" />
    </div>
    <header v-if="!hideHeader" class="kanban-column-header">
      <div class="column-heading">
        <span
          class="column-count"
          :class="Number.isFinite(columnTotal)
            ? getIndicatorClass(column.indicator)
            : 'loading'"
          :title="collapsed
            ? undefined
            : __('Double-click to open filtered list')"
          @dblclick.prevent.stop="onCountDblclick"
        >
          {{ totalDisplay }}
        </span>
        <!--
          In-flow title stays for layout + Sortable handle. When a child panel is
          open, a transparent Teleport copy paints above the panel (z>50) without
          raising column z-index or pulling the strip background.
        -->
        <h2
          :id="headingId"
          ref="titleInFlowRef"
          class="column-title"
          :class="{
            'column-title--draggable': canEditBoard && !hasCustomBody,
            'kanban-collapsed-chrome--placeholder': floatCollapsedChrome,
          }"
          :title="canEditBoard && !hasCustomBody ? __('Drag to reorder column') : undefined"
          :aria-hidden="floatCollapsedChrome ? 'true' : undefined"
        >
          {{ columnLabel }}
        </h2>
        <Teleport to="body">
          <h2
            v-if="floatCollapsedChrome"
            class="column-title kanban-collapsed-chrome--floating"
            :class="{ 'column-title--draggable': canEditBoard && !hasCustomBody }"
            :style="floatTitleStyle"
            :title="canEditBoard && !hasCustomBody ? __('Drag to reorder column') : undefined"
            @pointerdown="onFloatingTitlePointerDown"
            @dblclick.stop="onFloatingTitleDblclick"
          >
            {{ columnLabel }}
          </h2>
        </Teleport>
      </div>

      <div
        class="column-header-actions"
        :class="{ 'kanban-collapsed-chrome--placeholder': floatCollapsedChrome }"
        :aria-hidden="floatCollapsedChrome ? 'true' : undefined"
      >
        <div
          class="dinext-kanban-column-menu"
          @keydown.esc.prevent="closeColorMenu"
          @dblclick.stop
        >
          <button
            ref="colorMenuButtonInFlow"
            type="button"
            class="header-item"
            :tabindex="floatCollapsedChrome ? -1 : undefined"
            :aria-label="__('Change {0} column color', [columnLabel])"
            :aria-expanded="String(colorMenuOpen)"
            :aria-hidden="floatCollapsedChrome ? 'true' : undefined"
            @click="toggleColorMenu"
          >
            <svg class="icon icon-sm" aria-hidden="true">
              <use href="#icon-dot-horizontal"></use>
            </svg>
          </button>

          <!--
            Teleport to body (like move-card-menu) so the menu leaves the column
            stacking context without raising column z-index above the child panel.
          -->
          <Teleport to="body">
            <div
              v-if="colorMenuOpen"
              ref="colorMenuPanel"
              class="column-dropdown"
              role="group"
              :aria-label="__('Column colors')"
              :style="columnMenuStyle"
              @keydown.esc.prevent="closeColorMenu"
            >
              <div class="column-color-swatches">
                <button
                  v-for="indicator in indicators"
                  :key="indicator.name"
                  type="button"
                  class="indicator-choice"
                  :aria-label="__('Set {0} color to {1}', [columnLabel, indicator.name])"
                  @click="setIndicator(indicator.value)"
                >
                  <IndicatorPill :indicator="indicator.class" />
                  <span class="sr-only">{{ indicator.name }}</span>
                </button>
              </div>
              <button
                type="button"
                class="column-menu-action"
                :aria-label="collapsed
                  ? __('Open {0} column', [columnLabel], COLUMN_CTX)
                  : __('Collapse {0} column', [columnLabel], COLUMN_CTX)"
                @click="toggleCollapsedFromMenu"
              >
                <svg class="icon icon-sm" aria-hidden="true">
                  <use :href="collapsed ? '#icon-sidebar-expand' : '#icon-sidebar-collapse'"></use>
                </svg>
                <span>{{ collapsed
                  ? __('Open', [], COLUMN_CTX)
                  : __('Collapse', [], COLUMN_CTX) }}</span>
              </button>
              <button
                v-if="canEditBoard"
                type="button"
                class="column-menu-action"
                :aria-label="__('Hide {0} column', [columnLabel])"
                @click="hideColumn"
              >
                <svg class="icon icon-sm" aria-hidden="true">
                  <use href="#icon-hide"></use>
                </svg>
                <span>{{ __('Hide') }}</span>
              </button>
            </div>
          </Teleport>
        </div>

        <button
          v-if="createAllowed"
          v-show="!collapsed"
          type="button"
          class="header-item"
          :aria-label="__('Add {0} to {1}', [doctypeLabel, columnLabel])"
          :disabled="createBlocked"
          @click="startCreate"
          @dblclick.stop
        >
          <svg class="icon icon-sm" aria-hidden="true">
            <use href="#icon-add"></use>
          </svg>
        </button>
      </div>

      <Teleport to="body">
        <div
          v-if="floatCollapsedChrome"
          class="column-header-actions kanban-collapsed-chrome--floating"
          :style="floatMenuStyle"
          @dblclick.stop
        >
          <div
            class="dinext-kanban-column-menu"
            @keydown.esc.prevent="closeColorMenu"
            @dblclick.stop
          >
            <button
              ref="colorMenuButtonFloat"
              type="button"
              class="header-item"
              :aria-label="__('Change {0} column color', [columnLabel])"
              :aria-expanded="String(colorMenuOpen)"
              @click="toggleColorMenu"
            >
              <svg class="icon icon-sm" aria-hidden="true">
                <use href="#icon-dot-horizontal"></use>
              </svg>
            </button>
          </div>
        </div>
      </Teleport>
    </header>

    <slot v-if="hasCustomBody" name="body" />

    <VirtualList
      v-else-if="!headerOnly"
      ref="virtualListRef"
      v-model="cards"
      :key="`${laneKey ?? ''}-${column.column_name}-${dragSyncGeneration}`"
      role="list"
      tabindex="0"
      :aria-label="__('Cards in {0}', [columnLabel])"
      :aria-hidden="collapsed ? 'true' : undefined"
      @drag="drag"
      @drop="emits('drop', $event)"
      @bottom="loadNextPage"
      @scroll.passive="handleNativeScroll"
      :dataKey="'name'"
      :id="resolvedListId"
      class="kanban-card-list"
      :class="{ 'kanban-card-list--external-scroller': Boolean(externalScroller) }"
      :scroller="externalScroller || undefined"
      :handle="'.drag-handle.drag'"
      :disabled="dragDisabled"
      :keeps="cardsLimit"
      :group="dragGroup"
      chosenClass="chosen-card"
      ghostClass="ghost-card"
    >
      <template v-slot:item="{ record }">
        <div
          class="kanban-vl-item"
          :class="{
            'kanban-vl-item--panel-host': isPanelHost(record.name),
          }"
        >
          <KanbanCard
            :card="record"
            :config="config"
            :columnIndex="columnIndex"
            :laneIndex="laneIndex"
            :laneKey="laneKey"
            :childDepth="childDepth"
            :childScopeId="childScopeId"
          />
          <div
            v-if="isPanelHost(record.name)"
            :ref="setPanelSpacerRef"
            class="child-panel-spacer"
            :class="{ 'child-panel-spacer--animate': isSpacerAnimating(record.name) }"
            :style="{ '--child-panel-spacer-h': `${spacerHeightFor(record.name)}px` }"
            :data-panel-parent="record.name"
          />
        </div>
      </template>

      <template #footer>
        <p v-if="pagination.loading" class="column-loading" role="status">
          {{ __('Loading more data…') }}
        </p>
        <p
          v-if="column.cards.length === 0"
          class="empty-column empty-column--drop-target"
        >
          {{ __('No data') }}
        </p>
      </template>
    </VirtualList>

    <div
      v-if="!hasCustomBody && !headerOnly"
      v-show="!collapsed"
      class="column-footer-actions"
      :class="{
        'column-footer-actions--swimlane': Boolean(externalScroller),
      }"
    >
      <div v-if="createAllowed" class="addcard">
        <button
          type="button"
          @click="startCreate"
          class="btn btn-default btn-sm w-100"
          :disabled="createBlocked"
        >
          <svg class="icon icon-xs" aria-hidden="true">
            <use href="#icon-add"></use>
          </svg>
          <span>{{ __('Add {0}', [doctypeLabel]) }}</span>
        </button>
      </div>
      <button
        v-show="showScrollTop"
        type="button"
        class="column-scroll-top"
        :aria-label="__('Scroll to top of column', [], COLUMN_CTX)"
        :title="__('Scroll to top of column', [], COLUMN_CTX)"
        @click.stop="scrollColumnToTop"
      >
        <svg class="icon icon-xs" aria-hidden="true">
          <use href="#icon-up-line"></use>
        </svg>
      </button>
    </div>

    <div
      v-if="(externalScroller || childScopeId) && !hasCustomBody && !headerOnly"
      v-show="!collapsed"
      class="column-stick-room-dropzone"
      aria-hidden="true"
    />

    <div
      v-if="canEditBoard && !collapsed && !hideResize && !hideHeader"
      class="kanban-column-resize-handle"
      role="separator"
      aria-orientation="vertical"
      :aria-label="__('Drag to resize column', [], COLUMN_CTX)"
      :title="__('Drag to resize column. Hold Shift to resize all columns.', [], COLUMN_CTX)"
      @pointerdown.stop.prevent="onResizePointerDown"
      @dblclick.stop
    />
  </section>
</template>

<script setup>
import {
  computed,
  inject,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useSlots,
  watch,
} from "vue";
import { useStore } from "vuex";
import VirtualList from "vue-virtual-draglist";
import { getIndicators } from "../../utils/colors";
import {
  clampColumnWidthForResize,
  COLLAPSED_COLUMN_WIDTH_PX,
  COLUMN_COLLAPSE_ANIMATION_MS,
  getColumnKey,
  getIndicatorClass,
  isNearScrollEnd,
  QUICK_KANBAN_COLUMN_TRANSLATION_CONTEXT,
  resolveColumnWidthPx,
} from "../../utils/kanban";
import { openColumnListView } from "../../utils/listNavigation";
import { useDismissibleMenu } from "../../utils/menu";
import { getLaneStickyBottom } from "../../utils/menuMoveScroll";
import {
  childPanelDragGroupName,
  setSortableNearestParticipation,
} from "../../utils/childPanelBoard";
import { createCollapsedColumnExpandOnDrag } from "../../utils/collapsedColumnExpandOnDrag";
import {
  clearColumnSortableDraggingClass,
  setColumnSortableDraggingClass,
} from "../../utils/columnSortable";
import KanbanCard from "./KanbanCard.vue";
import IndicatorPill from "../IndicatorPill.vue";

const COLUMN_CTX = QUICK_KANBAN_COLUMN_TRANSLATION_CONTEXT
const SCROLL_TOP_VISIBLE_PX = 8
const store = useStore();
const slots = useSlots()
const canEditBoard = computed(() => store.getters.canEditBoard)
const cardsLimit = computed(() => {
  const loaded = props.column?.cards?.length || 0
  // Child panel has no inner scroll: render all loaded cards.
  if (props.childScopeId) {
    return Math.max(30, loaded + 5)
  }
  // Board-hosted ChildPanel: viewport-fill spacer inflates VL item height;
  // keep all loaded cards mounted so a mid-column host cannot virtualize away.
  const depth = Math.max(0, Number(props.childDepth) || 0)
  const openByDepth = store.state.childPanelByDepth || {}
  const scopeId = openByDepth[depth]
  const openParent = scopeId
    ? String(store.state.childPanels?.[scopeId]?.parentName || '')
    : ''
  const hasPanelHost = Boolean(
    openParent
    && (props.column?.cards || []).some((card) => String(card?.name || '') === openParent),
  )
  if (hasPanelHost) {
    return Math.max(30, loaded + 5)
  }
  return 30
})
const virtualListRef = ref(null)
const showScrollTop = ref(false)
let boundExternalScroller = null
let onExternalScroll = null
let boundListScroller = null
let onListScroll = null
let externalResizeObserver = null
let scrollTopRaf = null
const colorMenuButtonInFlow = ref(null)
const colorMenuButtonFloat = ref(null)
const colorMenuButton = ref(null)
const colorMenuPanel = ref(null)
const colorMenuOpen = ref(false)
const columnMenuStyle = ref({})
const columnRootRef = ref(null)
const titleInFlowRef = ref(null)
const floatTitleStyle = ref({})
const floatMenuStyle = ref({})
const resizePreviewWidth = ref(null)
const __ = globalThis.__
const indicators = computed(() => getIndicators())
let resizeSession = null
let floatChromeRaf = null
let floatChromeSettleTimer = null
let floatChromeResizeObserver = null

useDismissibleMenu({
  isOpen: colorMenuOpen,
  triggerRef: colorMenuButton,
  menuRef: colorMenuPanel,
  close: closeColorMenu,
})

watch([colorMenuButtonInFlow, colorMenuButtonFloat], () => {
  syncColorMenuButtonRef()
})

const props = defineProps({
  column: {
    type: Object,
    required: true,
    default: () => ({ cards: [] }),
  },
  config: { type: Object, required: true },
  columnIndex: { type: Number, required: true },
  laneIndex: { type: Number, default: null },
  laneKey: { type: [String, Number], default: null },
  listId: { type: Number, default: null },
  hideHeader: { type: Boolean, default: false },
  hideResize: { type: Boolean, default: false },
  headerOnly: { type: Boolean, default: false },
  externalScroller: { type: Object, default: null },
  totalOverride: { type: Number, default: null },
  childScopeId: { type: String, default: null },
  childDepth: { type: Number, default: 0 },
});

const emits = defineEmits(["drop", "dragstart"]);
const hasCustomBody = computed(() => Boolean(slots.body))
const headingId = `kanban-column-${props.laneKey ?? ''}-${props.column.name || props.columnIndex}`
const resolvedListId = computed(() => (
  Number.isFinite(props.listId) ? props.listId : props.columnIndex
))
const cards = computed({
  get: () => props.column.cards,
  set: (value) => store.commit("SET_COLUMN_CARDS", {
    columnIndex: props.columnIndex,
    laneIndex: props.laneIndex,
    childScopeId: props.childScopeId,
    cards: value,
  }),
})
const dragDisabled = computed(
  () => Object.keys(store.state.pendingMoves).length > 0,
)
const activeDrag = computed(() => store.getters.activeDragCard)
const dragSyncGeneration = computed(() => store.state.dragSyncGeneration)
function flatColumnIndexForPolicy() {
  if (props.laneIndex == null) {
    return props.columnIndex
  }
  return store.state.columns.findIndex(
    (column) => column.column_name === props.column.column_name,
  )
}
function isTargetDropAllowed(cardName) {
  if (props.laneKey != null) {
    return store.getters.isCellDropAllowed({
      cardName,
      columnIndex: flatColumnIndexForPolicy(),
      laneColumnIndex: props.columnIndex,
      laneKey: props.laneKey,
    })
  }
  return store.getters.isDropAllowed({
    cardName,
    columnIndex: flatColumnIndexForPolicy(),
  })
}
const childPanelOrdinal = computed(() => {
  if (!props.childScopeId) {
    return null
  }
  const ordinal = store.state.childPanels?.[props.childScopeId]?.ordinal
  return Number.isFinite(ordinal) ? ordinal : null
})
/** Only deepest open child panel (or board when none open) joins Sortable nearest. */
const participateInSortableNearest = computed(() => {
  const maxDepth = store.getters.maxOpenChildPanelDepth
  if (maxDepth == null) {
    return true
  }
  return Number(props.childDepth) === maxDepth + 1
})
const dragGroup = computed(() => {
  // sortable-dnd ignores put as a function; scoped name + put:true is enough.
  // Never fall back to board group while childScopeId is set (ordinal may lag).
  const groupName = props.childScopeId
    ? childPanelDragGroupName(
      Number.isFinite(childPanelOrdinal.value) ? childPanelOrdinal.value : -1,
    )
    : childPanelDragGroupName(null)
  if (globalThis.__dinextKanbanPermissiveMoves) {
    return groupName
  }
  return {
    name: groupName,
    pull: true,
    put: true,
  }
})

function syncSortableNearestParticipation() {
  const root = virtualListRef.value?.$el
  if (!root) {
    return
  }
  setSortableNearestParticipation(root, participateInSortableNearest.value)
}
const columnKey = computed(() => getColumnKey(props.column))
const collapsed = computed(
  () => store.getters.isColumnCollapsed(columnKey.value),
)
const childPanelOpen = computed(() => store.getters.maxOpenChildPanelDepth != null)
/** Float title + menu above child panel without raising column z-index. */
const floatCollapsedChrome = computed(
  () => collapsed.value && childPanelOpen.value && !props.hideHeader,
)

function syncColorMenuButtonRef() {
  colorMenuButton.value = floatCollapsedChrome.value
    ? colorMenuButtonFloat.value
    : colorMenuButtonInFlow.value
}

function rectToFixedStyle(rect, color, { centerWithVerticalTitle = false } = {}) {
  if (!rect) {
    return {}
  }
  if (centerWithVerticalTitle) {
    return {
      top: `${rect.top + rect.height / 2}px`,
      left: `${rect.left + rect.width / 2}px`,
      transform: 'translate(-50%, -50%) rotate(180deg)',
      color,
    }
  }
  return {
    top: `${rect.top}px`,
    left: `${rect.left}px`,
    width: `${rect.width}px`,
    height: `${rect.height}px`,
    color,
  }
}

function syncFloatCollapsedChrome() {
  if (!floatCollapsedChrome.value) {
    floatTitleStyle.value = {}
    floatMenuStyle.value = {}
    syncColorMenuButtonRef()
    return
  }
  const color = `var(--text-on-${getIndicatorClass(props.column.indicator)}, var(--text-color))`
  const titleRect = titleInFlowRef.value?.getBoundingClientRect?.()
  floatTitleStyle.value = rectToFixedStyle(titleRect, color, {
    centerWithVerticalTitle: true,
  })
  const menuEl = colorMenuButtonInFlow.value?.closest?.('.column-header-actions')
  const menuRect = menuEl?.getBoundingClientRect?.()
  floatMenuStyle.value = rectToFixedStyle(menuRect, color)
  syncColorMenuButtonRef()
}

function scheduleFloatCollapsedChromeSync() {
  if (floatChromeRaf) {
    return
  }
  floatChromeRaf = requestAnimationFrame(() => {
    floatChromeRaf = null
    syncFloatCollapsedChrome()
  })
}

/**
 * Column width CSS transitions for COLUMN_COLLAPSE_ANIMATION_MS; one nextTick
 * sync leaves floats at pre-collapse coords (title over the neighbor). Re-sync
 * after the animation settles. Also used when any column collapses (reflow).
 */
function scheduleFloatCollapsedChromeSyncAfterSettle() {
  if (floatChromeSettleTimer != null) {
    clearTimeout(floatChromeSettleTimer)
  }
  floatChromeSettleTimer = setTimeout(() => {
    floatChromeSettleTimer = null
    // Sync immediately after settle — do not only queue rAF (can miss under
    // batching / fake timers while the strip has already finished animating).
    syncFloatCollapsedChrome()
    scheduleFloatCollapsedChromeSync()
  }, COLUMN_COLLAPSE_ANIMATION_MS)
}

function requestFloatCollapsedChromeLayoutSync() {
  if (!floatCollapsedChrome.value) {
    return
  }
  syncFloatCollapsedChrome()
  scheduleFloatCollapsedChromeSync()
  scheduleFloatCollapsedChromeSyncAfterSettle()
}

function bindFloatChromeResizeObserver() {
  unbindFloatChromeResizeObserver()
  const root = columnRootRef.value
  if (!(root instanceof Element) || typeof ResizeObserver !== 'function') {
    return
  }
  floatChromeResizeObserver = new ResizeObserver(() => {
    if (floatCollapsedChrome.value) {
      scheduleFloatCollapsedChromeSync()
    }
  })
  floatChromeResizeObserver.observe(root)
}

function unbindFloatChromeResizeObserver() {
  floatChromeResizeObserver?.disconnect?.()
  floatChromeResizeObserver = null
}

function onFloatingTitleDblclick() {
  setCollapsed(!collapsed.value)
}

/**
 * Floating title is teleported outside the Sortable container. Forward primary
 * pointerdown to the in-flow `.column-title--draggable` so column reorder works
 * (with forceFallback Sortable + real pointermove).
 */
function onFloatingTitlePointerDown(event) {
  if (!(canEditBoard.value && !hasCustomBody.value)) {
    return
  }
  if (event.button !== 0) {
    return
  }
  const handle = titleInFlowRef.value
  if (!(handle instanceof Element)) {
    return
  }
  event.preventDefault()
  // Hide floats before Sortable samples elementFromPoint (avoids end-append jump).
  setColumnSortableDraggingClass()
  const previousPointerEvents = handle.style.pointerEvents
  handle.style.pointerEvents = 'auto'
  const eventInit = {
    bubbles: true,
    cancelable: true,
    composed: true,
    pointerId: event.pointerId,
    pointerType: event.pointerType,
    isPrimary: event.isPrimary,
    clientX: event.clientX,
    clientY: event.clientY,
    screenX: event.screenX,
    screenY: event.screenY,
    ctrlKey: event.ctrlKey,
    shiftKey: event.shiftKey,
    altKey: event.altKey,
    metaKey: event.metaKey,
    button: event.button,
    buttons: event.buttons,
  }
  try {
    handle.dispatchEvent(new PointerEvent('pointerdown', eventInit))
  } catch {
    // PointerEvent unavailable — mousedown below is enough.
  }
  handle.dispatchEvent(new MouseEvent('mousedown', eventInit))

  const restorePointerEvents = () => {
    handle.style.pointerEvents = previousPointerEvents
    clearColumnSortableDraggingClass()
    window.removeEventListener('pointerup', restorePointerEvents, true)
    window.removeEventListener('pointercancel', restorePointerEvents, true)
    window.removeEventListener('mouseup', restorePointerEvents, true)
  }
  window.addEventListener('pointerup', restorePointerEvents, true)
  window.addEventListener('pointercancel', restorePointerEvents, true)
  window.addEventListener('mouseup', restorePointerEvents, true)
}

function onFloatChromeScrollOrResize() {
  if (!floatCollapsedChrome.value) {
    return
  }
  scheduleFloatCollapsedChromeSync()
}
const columnDropClasses = computed(() => {
  if (hasCustomBody.value || props.headerOnly) {
    return {}
  }
  // Classic columns, swimlane cells (hideHeader + externalScroller), and child panels.
  if (props.hideHeader && !props.externalScroller && !props.childScopeId) {
    return {}
  }
  if (!activeDrag.value?.cardName) {
    return {}
  }
  const allowed = isTargetDropAllowed(activeDrag.value.cardName)
  return {
    'kanban-column-drop-allowed': allowed,
    'kanban-column-drop-forbidden': !allowed,
  }
})
const columnWidthPx = computed(() => {
  if (Number.isFinite(resizePreviewWidth.value)) {
    return resizePreviewWidth.value
  }
  return resolveColumnWidthPx(props.column)
})
const columnClasses = computed(() => ({
  ...columnDropClasses.value,
  'kanban-column--collapsed': collapsed.value,
  'kanban-column--resizing': Number.isFinite(resizePreviewWidth.value),
  'kanban-column--cell': props.hideHeader,
  'kanban-column--header-only': props.headerOnly,
  'kanban-column--external-scroller': Boolean(props.externalScroller),
  'kanban-column--swimlane-shell': hasCustomBody.value,
  'kanban-column--child-panel-host': isChildPanelHostColumn.value,
  'kanban-column--has-cards': props.column.cards.length > 0,
}))
const showForbiddenOverlay = computed(() => {
  if (hasCustomBody.value || props.headerOnly) {
    return false
  }
  if (props.hideHeader && !props.externalScroller && !props.childScopeId) {
    return false
  }
  if (!activeDrag.value?.cardName) {
    return false
  }
  return !isTargetDropAllowed(activeDrag.value.cardName)
})
const pagination = computed(() => {
  if (props.childScopeId) {
    return store.getters.getChildColumnPagination(
      props.childScopeId,
      props.column.column_name,
    )
  }
  if (props.laneKey != null && store.getters.swimlanesEnabled) {
    return store.getters.getCellPagination(props.laneKey, props.column.column_name)
  }
  return store.state.columnPagination[columnKey.value] || {
    loading: false,
    hasMore: false,
  }
})
const columnTotal = computed(() => {
  if (Number.isFinite(props.totalOverride)) {
    return props.totalOverride
  }
  if (props.childScopeId) {
    return store.state.childPanels[props.childScopeId]?.columnTotals?.[props.column.column_name]
  }
  if (props.laneKey != null && store.getters.swimlanesEnabled) {
    return store.getters.getCellTotal(props.laneKey, props.column.column_name)
  }
  return store.state.columnTotals[columnKey.value]
})

const childPanelSpacerHeights = inject('childPanelSpacerHeights', ref({}))
const childPanelSpacerHostLanes = inject('childPanelSpacerHostLanes', ref({}))
const childPanelSpacerAnimatingParents = inject('childPanelSpacerAnimatingParents', ref({}))
const syncChildPanelGeometry = inject('syncChildPanelGeometry', () => {})
const registerChildColumnRef = inject('registerChildColumnRef', null)
let panelSpacerEl = null
let geometryColumnScrollEl = null
let onGeometryColumnScroll = null

function childColumnRefHandle() {
  return {
    scrollToCard,
    getRootEl: () => columnRootRef.value,
    $el: columnRootRef.value,
  }
}

function syncChildColumnRegistration(el) {
  if (!props.childScopeId || !registerChildColumnRef) {
    return
  }
  registerChildColumnRef(props.childScopeId, props.columnIndex, el)
}

/** Every panel host reserves vertical space; panels themselves are board-hosted. */
const hostPanelDepth = computed(() => props.childDepth)

function matchesSpacerHostLane(cardName) {
  const hostLane = childPanelSpacerHostLanes.value?.[cardName]
  if (hostLane == null || hostLane === '') {
    return true
  }
  if (props.laneKey == null || String(props.laneKey).trim() === '') {
    return false
  }
  return String(props.laneKey) === String(hostLane)
}

function isPanelHost(cardName) {
  if (store.getters.isChildPanelHostFor(cardName, hostPanelDepth.value, props.laneKey)) {
    return true
  }
  // Keep spacer DOM during leave (height → 0) while exit buffer holds the key.
  if (!Object.prototype.hasOwnProperty.call(
    childPanelSpacerHeights.value || {},
    cardName,
  )) {
    return false
  }
  return matchesSpacerHostLane(cardName)
}

const isChildPanelHostColumn = computed(() => {
  const cards = props.column?.cards || []
  return cards.some((card) => isPanelHost(card?.name))
})

function spacerHeightFor(cardName) {
  return Math.max(0, Number(childPanelSpacerHeights.value?.[cardName]) || 0)
}

function isSpacerAnimating(cardName) {
  return Boolean(childPanelSpacerAnimatingParents.value?.[cardName])
}

function setPanelSpacerRef(el) {
  panelSpacerEl = el || null
  bindGeometryScrollListeners()
  syncChildPanelGeometry()
}

function unbindGeometryScrollListeners() {
  if (geometryColumnScrollEl && onGeometryColumnScroll) {
    geometryColumnScrollEl.removeEventListener('scroll', onGeometryColumnScroll)
  }
  geometryColumnScrollEl = null
  onGeometryColumnScroll = null
}

function bindGeometryScrollListeners() {
  unbindGeometryScrollListeners()
  if (!panelSpacerEl) {
    return
  }
  const columnScroller = panelSpacerEl.closest?.('.kanban-card-list')
  if (columnScroller) {
    geometryColumnScrollEl = columnScroller
    onGeometryColumnScroll = () => syncChildPanelGeometry()
    columnScroller.addEventListener('scroll', onGeometryColumnScroll, { passive: true })
  }
}

watch(
  () => store.state.childPanelByDepth[hostPanelDepth.value],
  async () => {
    await nextTick()
    bindGeometryScrollListeners()
    syncChildPanelGeometry()
  },
)
const totalDisplay = computed(
  () => Number.isFinite(columnTotal.value) ? columnTotal.value : '…',
)
const columnLabel = computed(
  () => props.column.display_name || props.column.column_name,
)
const doctypeLabel = computed(() => __(props.config.ref_doctype))
const columnAriaLabel = computed(() => {
  if (activeDrag.value?.cardName) {
    const allowed = isTargetDropAllowed(activeDrag.value.cardName)
    if (allowed) {
      return __('{0}, drop allowed', [columnLabel.value])
    }
    return __('{0}, drop not allowed', [columnLabel.value])
  }
  const base = Number.isFinite(columnTotal.value)
    ? __('{0}, {1} records', [columnLabel.value, columnTotal.value])
    : __('{0}, total loading', [columnLabel.value])
  if (collapsed.value) {
    return __('{0}, collapsed', [base], COLUMN_CTX)
  }
  return base
})

function setCollapsed(nextCollapsed) {
  store.commit('SET_COLUMN_COLLAPSED', {
    columnKey: columnKey.value,
    collapsed: nextCollapsed,
  })
}

function toggleCollapsedFromMenu() {
  setCollapsed(!collapsed.value)
  closeColorMenu()
}

function onCountDblclick() {
  if (collapsed.value) {
    setCollapsed(false)
    return
  }
  openListForColumn()
}

function onColumnDblclick(event) {
  const target = event.target
  if (!(target instanceof Element)) {
    return
  }
  if (
    target.closest('.column-count')
    || target.closest('.dinext-kanban-column-menu')
    || target.closest('.header-item')
    || target.closest('.kanban-card')
    || target.closest('.addcard')
    || target.closest('.column-footer-actions')
    || target.closest('.column-scroll-top')
    || target.closest('button')
    || target.closest('a')
  ) {
    return
  }
  setCollapsed(!collapsed.value)
}

function clearExpandOnDragTimer() {
  expandOnDrag.clear()
}

function scheduleExpandOnDrag() {
  expandOnDrag.schedule()
}

const expandOnDrag = createCollapsedColumnExpandOnDrag({
  shouldSchedule: () => Boolean(collapsed.value && activeDrag.value?.cardName),
  shouldExpand: () => Boolean(collapsed.value && activeDrag.value?.cardName),
  expand: () => setCollapsed(false),
})

function isLeavingColumn(event) {
  const related = event.relatedTarget
  const root = columnRootRef.value
  if (!(related instanceof Node) || !root) {
    return true
  }
  return !root.contains(related)
}

function onColumnPointerEnter() {
  scheduleExpandOnDrag()
}

function onColumnPointerLeave(event) {
  if (isLeavingColumn(event)) {
    clearExpandOnDragTimer()
  }
}

function onColumnDragEnter(event) {
  event.preventDefault?.()
  scheduleExpandOnDrag()
}

function onColumnDragLeave(event) {
  if (isLeavingColumn(event)) {
    clearExpandOnDragTimer()
  }
}

function endResizeSession() {
  if (!resizeSession) {
    return
  }
  const { pointerId, onMove, onUp, onCancel } = resizeSession
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  window.removeEventListener('pointercancel', onCancel)
  document.body.classList.remove('kanban-column-resize-active')
  try {
    columnRootRef.value?.releasePointerCapture?.(pointerId)
  } catch {
    // Pointer may already be released.
  }
  resizeSession = null
}

function applyResizePreview(widthPx, resizeAll, previousWidths) {
  const nextWidth = clampColumnWidthForResize(widthPx)
  resizePreviewWidth.value = nextWidth
  if (resizeAll) {
    const widths = {}
    for (const column of store.state.columns) {
      widths[column.column_name] = nextWidth
    }
    store.commit('UPDATE_COLUMN_WIDTHS', widths)
    return nextWidth
  }
  store.commit('UPDATE_COLUMN_WIDTHS', {
    ...previousWidths,
    [props.column.column_name]: nextWidth,
  })
  return nextWidth
}

function onResizePointerDown(event) {
  if (!canEditBoard.value || collapsed.value || event.button !== 0) {
    return
  }
  const startX = event.clientX
  const startWidth = resolveColumnWidthPx(props.column)
  const previousWidths = Object.fromEntries(
    store.state.columns.map((column) => [
      column.column_name,
      column.custom_column_width,
    ]),
  )

  const onMove = (moveEvent) => {
    const delta = moveEvent.clientX - startX
    applyResizePreview(startWidth + delta, moveEvent.shiftKey, previousWidths)
  }

  const finish = async (endEvent) => {
    const delta = endEvent.clientX - startX
    const resizeAll = Boolean(endEvent.shiftKey)
    const nextWidth = clampColumnWidthForResize(startWidth + delta)
    endResizeSession()
    resizePreviewWidth.value = null

    if (!resizeAll && nextWidth === startWidth) {
      store.commit('UPDATE_COLUMN_WIDTHS', previousWidths)
      return
    }

    const widths = resizeAll
      ? Object.fromEntries(
        store.state.columns.map((column) => [column.column_name, nextWidth]),
      )
      : { [props.column.column_name]: nextWidth }

    store.commit('UPDATE_COLUMN_WIDTHS', {
      ...previousWidths,
      ...widths,
    })

    try {
      await store.dispatch('setColumnWidths', widths)
    } catch {
      store.commit('UPDATE_COLUMN_WIDTHS', previousWidths)
    }
  }

  const onUp = (upEvent) => {
    finish(upEvent)
  }
  const onCancel = (cancelEvent) => {
    endResizeSession()
    resizePreviewWidth.value = null
    store.commit('UPDATE_COLUMN_WIDTHS', previousWidths)
    cancelEvent.preventDefault?.()
  }

  resizeSession = {
    pointerId: event.pointerId,
    onMove,
    onUp,
    onCancel,
  }
  document.body.classList.add('kanban-column-resize-active')
  columnRootRef.value?.setPointerCapture?.(event.pointerId)
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
  window.addEventListener('pointercancel', onCancel)
  applyResizePreview(startWidth, event.shiftKey, previousWidths)
}

onMounted(() => {
  syncChildColumnRegistration(childColumnRefHandle())
  window.addEventListener('scroll', onFloatChromeScrollOrResize, true)
  window.addEventListener('resize', onFloatChromeScrollOrResize)
  nextTick(() => {
    bindScrollTopListeners()
    syncSortableNearestParticipation()
    syncChildColumnRegistration(childColumnRefHandle())
    syncFloatCollapsedChrome()
    if (floatCollapsedChrome.value) {
      bindFloatChromeResizeObserver()
      scheduleFloatCollapsedChromeSyncAfterSettle()
    }
  })
})

onBeforeUnmount(() => {
  syncChildColumnRegistration(null)
  unbindGeometryScrollListeners()
  unbindFloatChromeResizeObserver()
  window.removeEventListener('scroll', onFloatChromeScrollOrResize, true)
  window.removeEventListener('resize', onFloatChromeScrollOrResize)
  if (floatChromeRaf != null) {
    cancelAnimationFrame(floatChromeRaf)
    floatChromeRaf = null
  }
  if (floatChromeSettleTimer != null) {
    clearTimeout(floatChromeSettleTimer)
    floatChromeSettleTimer = null
  }
  if (scrollTopRaf != null) {
    cancelAnimationFrame(scrollTopRaf)
    scrollTopRaf = null
  }
  unbindScrollTopListeners()
  clearExpandOnDragTimer()
  if (resizeSession) {
    const previousWidths = Object.fromEntries(
      store.state.columns.map((column) => [
        column.column_name,
        column.custom_column_width,
      ]),
    )
    endResizeSession()
    resizePreviewWidth.value = null
    store.commit('UPDATE_COLUMN_WIDTHS', previousWidths)
  }
})

function drag(evt) {
  emits("dragstart", {
    cardName: evt.key,
    fromColumn: props.columnIndex,
    fromIndex: evt.index,
    fromLaneIndex: props.laneIndex,
    fromLaneKey: props.laneKey,
    childScopeId: props.childScopeId,
    childDepth: props.childDepth,
  })
}

function loadNextPage() {
  if (pagination.value.loading || !pagination.value.hasMore) {
    return Promise.resolve(false)
  }
  if (props.childScopeId) {
    return store.dispatch("loadChildColumnPage", {
      scopeId: props.childScopeId,
      columnIndex: props.columnIndex,
      args: window.cur_list?.get_args?.(),
    }).catch(() => {})
  }
  if (props.laneIndex != null && store.getters.swimlanesEnabled) {
    return store.dispatch("loadCellPage", {
      laneIndex: props.laneIndex,
      columnIndex: props.columnIndex,
      args: window.cur_list?.get_args?.(),
    }).catch(() => {})
  }
  return store.dispatch("loadColumnPage", {
    columnIndex: props.columnIndex,
    args: window.cur_list?.get_args?.(),
  }).catch(() => {})
}

function handleNativeScroll(event) {
  updateScrollTopVisibility(event.currentTarget)
  if (isNearScrollEnd(event.currentTarget)) {
    loadNextPage()
  }
}

const columnCreateOptions = computed(
  () => store.state.createOptionsByColumn?.[props.column.column_name],
)
/** Hide when server policy explicitly denies create for this column. */
const createAllowed = computed(() => columnCreateOptions.value?.allowed !== false)
/** Create only inside the deepest open child panel (or anywhere when none open). */
const createOutsideActiveChildArea = computed(() => {
  const maxDepth = store.getters.maxOpenChildPanelDepth
  if (maxDepth == null) {
    return false
  }
  return Number(props.childDepth) !== maxDepth + 1
})
/** Keep clickable while options still loading (blocked message on click). */
const createBlocked = computed(() => (
  Boolean(columnCreateOptions.value && columnCreateOptions.value.allowed === false)
  || createOutsideActiveChildArea.value
))

function startCreate(_columnName) {
  if (createBlocked.value) {
    return
  }
  store.dispatch('startCreateCard', {
    columnIndex: props.columnIndex,
    column: props.column,
    laneKey: props.laneKey,
    childScopeId: props.childScopeId,
  })
}

function resolveScrollElement(scroller) {
  if (!scroller) {
    return null
  }
  if (scroller instanceof Element) {
    return scroller
  }
  if (scroller?.$el instanceof Element) {
    return scroller.$el
  }
  if (scroller?.value instanceof Element) {
    return scroller.value
  }
  return null
}

function updateScrollTopVisibility(listEl = null) {
  if (collapsed.value || props.column.cards.length === 0) {
    showScrollTop.value = false
    return
  }
  const external = resolveScrollElement(props.externalScroller)
  if (external) {
    const columnEl = columnRootRef.value
    if (!columnEl) {
      showScrollTop.value = false
      return
    }
    const stickyBottom = getLaneStickyBottom(external, columnEl)
    showScrollTop.value = (
      columnEl.getBoundingClientRect().top < stickyBottom - SCROLL_TOP_VISIBLE_PX
    )
    return
  }
  const scrollList = listEl || columnRootRef.value?.querySelector('.kanban-card-list')
  if (!scrollList) {
    showScrollTop.value = false
    return
  }
  showScrollTop.value = scrollList.scrollTop > SCROLL_TOP_VISIBLE_PX
}

function scheduleScrollTopUpdate() {
  if (scrollTopRaf != null) {
    return
  }
  scrollTopRaf = requestAnimationFrame(() => {
    scrollTopRaf = null
    updateScrollTopVisibility()
  })
}

function unbindScrollTopListeners() {
  if (boundExternalScroller && onExternalScroll) {
    boundExternalScroller.removeEventListener('scroll', onExternalScroll)
  }
  boundExternalScroller = null
  onExternalScroll = null
  if (boundListScroller && onListScroll) {
    boundListScroller.removeEventListener('scroll', onListScroll)
  }
  boundListScroller = null
  onListScroll = null
  if (externalResizeObserver) {
    externalResizeObserver.disconnect()
    externalResizeObserver = null
  }
}

function bindScrollTopListeners() {
  unbindScrollTopListeners()
  const external = resolveScrollElement(props.externalScroller)
  if (external) {
    boundExternalScroller = external
    onExternalScroll = () => scheduleScrollTopUpdate()
    external.addEventListener('scroll', onExternalScroll, { passive: true })
    if (typeof ResizeObserver !== 'undefined') {
      externalResizeObserver = new ResizeObserver(() => scheduleScrollTopUpdate())
      externalResizeObserver.observe(external)
      if (columnRootRef.value) {
        externalResizeObserver.observe(columnRootRef.value)
      }
    }
    scheduleScrollTopUpdate()
    return
  }
  const listEl = columnRootRef.value?.querySelector('.kanban-card-list')
  if (listEl) {
    boundListScroller = listEl
    onListScroll = () => updateScrollTopVisibility(listEl)
    listEl.addEventListener('scroll', onListScroll, { passive: true })
  }
  updateScrollTopVisibility(listEl)
}

function scrollColumnToTop() {
  const external = resolveScrollElement(props.externalScroller)
  if (external) {
    const columnEl = columnRootRef.value
    if (!columnEl) {
      return
    }
    const stickyBottom = getLaneStickyBottom(external, columnEl)
    const nextTop = external.scrollTop
      + (columnEl.getBoundingClientRect().top - stickyBottom)
    external.scrollTo({ top: Math.max(0, nextTop), behavior: 'smooth' })
    return
  }

  const listEl = columnRootRef.value?.querySelector('.kanban-card-list')
  if (listEl) {
    listEl.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

watch(
  () => [
    props.externalScroller,
    props.column.column_name,
    props.laneKey,
    dragSyncGeneration.value,
  ],
  () => {
    nextTick(() => {
      bindScrollTopListeners()
      syncSortableNearestParticipation()
    })
  },
  { immediate: true },
)

watch(
  participateInSortableNearest,
  () => {
    nextTick(() => syncSortableNearestParticipation())
  },
)

watch(
  floatCollapsedChrome,
  (enabled) => {
    nextTick(() => {
      syncFloatCollapsedChrome()
      if (enabled) {
        scheduleFloatCollapsedChromeSyncAfterSettle()
        bindFloatChromeResizeObserver()
      } else {
        unbindFloatChromeResizeObserver()
        if (floatChromeSettleTimer != null) {
          clearTimeout(floatChromeSettleTimer)
          floatChromeSettleTimer = null
        }
      }
    })
  },
)

watch(
  () => store.state.collapsedColumns,
  () => {
    requestFloatCollapsedChromeLayoutSync()
  },
  { deep: true },
)

watch(
  () => [
    props.column.indicator,
    props.column.display_name,
    props.column.column_name,
    columnWidthPx.value,
  ],
  () => {
    if (floatCollapsedChrome.value) {
      requestFloatCollapsedChromeLayoutSync()
    }
  },
)

watch(
  () => [props.column.cards.length, collapsed.value],
  () => {
    if (props.externalScroller) {
      scheduleScrollTopUpdate()
      return
    }
    updateScrollTopVisibility()
  },
)

async function openListForColumn() {
  const hideChildren = !store.state.show_child_tasks && store.state.config?.parent_field
  const list = globalThis.cur_list
  let hiddenChildNames = hideChildren ? store.state.hiddenBoardChildNames : []
  if (hideChildren && store.state.deskPaging) {
    const { boardGeneration, columnRequestGeneration } = store.state
    try {
      const { message } = await frappe.call({
        method: 'dinext_kanban.api.get_hidden_children_for_column_list',
        args: { board_name: props.config.board_name, ...store.state.deskArgs },
      })
      hiddenChildNames = message || []
    } catch {
      return
    }
    if (boardGeneration !== store.state.boardGeneration
      || columnRequestGeneration !== store.state.columnRequestGeneration
      || list !== globalThis.cur_list) return
  }
  openColumnListView(props.config, props.column, globalThis.cur_list, {
    hiddenChildNames,
  })
}

function getColumnStyle(columnIndicator) {
  if (props.hideHeader) {
    return {
      backgroundColor: 'transparent',
      color: 'inherit',
      width: '100%',
      maxWidth: 'none',
      flexBasis: 'auto',
      minHeight: 0,
    }
  }
  const color = getIndicatorClass(columnIndicator);
  const style = {
    backgroundColor: `var(--kanban-column-${color})`,
    color: `var(--text-on-${color}, var(--text-color))`,
  }
  if (props.headerOnly) {
    style.width = '100%'
    style.flexBasis = 'auto'
    style.maxWidth = 'none'
    style.minHeight = 0
    return style
  }
  const widthPx = collapsed.value
    ? COLLAPSED_COLUMN_WIDTH_PX
    : columnWidthPx.value
  style.width = `${widthPx}px`
  style.flexBasis = `${widthPx}px`
  return style
}

function setIndicator(indicator) {
  store.dispatch("setIndicator", {
    indicator,
    columnIndex: props.columnIndex,
  });
  closeColorMenu()
}

function hideColumn() {
  closeColorMenu()
  store.dispatch("hideColumn", {
    columnIndex: props.columnIndex,
  })
}

function closeColorMenu({ restoreFocus = true } = {}) {
  colorMenuOpen.value = false
  columnMenuStyle.value = {}
  if (restoreFocus) nextTick(() => colorMenuButton.value?.focus())
}

function positionColorMenu() {
  const triggerRect = colorMenuButton.value?.getBoundingClientRect()
  const menuRect = colorMenuPanel.value?.getBoundingClientRect()
  if (!triggerRect || !menuRect) return

  const margin = 8
  const gap = 4
  let left
  let top

  if (collapsed.value) {
    const preferredLeft = triggerRect.right + gap
    const flippedLeft = triggerRect.left - menuRect.width - gap
    left = preferredLeft + menuRect.width <= window.innerWidth - margin
      ? Math.max(margin, preferredLeft)
      : Math.max(margin, Math.min(flippedLeft, window.innerWidth - menuRect.width - margin))

    const preferredTop = triggerRect.top
    top = preferredTop + menuRect.height <= window.innerHeight - margin
      ? Math.max(margin, preferredTop)
      : Math.max(margin, triggerRect.bottom - menuRect.height)
  } else {
    // Expanded: below the trigger, right-aligned (matches former absolute top/right).
    left = Math.max(
      margin,
      Math.min(triggerRect.right - menuRect.width, window.innerWidth - menuRect.width - margin),
    )
    const preferredTop = triggerRect.bottom + gap
    top = preferredTop + menuRect.height <= window.innerHeight - margin
      ? Math.max(margin, preferredTop)
      : Math.max(margin, triggerRect.top - menuRect.height - gap)
  }

  columnMenuStyle.value = {
    top: `${top}px`,
    left: `${left}px`,
    visibility: 'visible',
  }
}

function toggleColorMenu() {
  if (colorMenuOpen.value) {
    closeColorMenu()
    return
  }

  columnMenuStyle.value = { visibility: 'hidden' }
  colorMenuOpen.value = true
  nextTick(() => positionColorMenu())
}

function scrollToCard(cardName, cardIndex) {
  if (Number.isFinite(cardIndex)) {
    virtualListRef.value?.scrollToIndex?.(cardIndex)
    return
  }
  virtualListRef.value?.scrollToKey?.(cardName)
}

defineExpose({
  scrollToCard,
  updateScrollTopVisibility,
  getRootEl: () => columnRootRef.value,
})
</script>
