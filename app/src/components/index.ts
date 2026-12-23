// Les composants de l'appli. Une page n'écrit ni couleur ni taille : elle assemble ces briques.
export { AppShell, type AppShellProps, type NavItem } from './AppShell';
export { AppVersion, type AppVersionProps } from './AppVersion';
export { Card, type CardProps } from './Card';
export {
  Chart,
  type ChartBand,
  type ChartMark,
  type ChartPoint,
  type ChartProps,
  type ChartReference,
  type ChartSeries,
  type ChartX,
  type ChartXRow,
  type ChartY,
} from './Chart';
export { Button, Checkbox, PeriodSelect, SegmentedControl, Select, StarToggle, TextField, type CheckboxProps } from './Controls';
export { ConfirmDialog, type ConfirmDialogProps } from './ConfirmDialog';
export { CornerPlace, type CornerPlaceProps } from './CornerPlace';
export { DataTable, type Column, type DataTableProps } from './DataTable';
export { EmptyState } from './EmptyState';
export { FilterMenu, type FilterMenuProps, type FilterOption } from './FilterMenu';
export { Icon, type IconName } from './Icon';
export { InfoTip } from './InfoTip';
export { LapSpread, type LapSpreadLap, type LapSpreadProps } from './LapSpread';
export { Columns, Grid, Inline, PageHeader, Section, Stack } from './Layout';
export { Legend, type LegendItem, type LegendMarker, type LegendTone } from './Legend';
export { OfflineState } from './OfflineState';
export { MomentCard, type MomentCardProps, type MomentFacts } from './MomentCard';
export { MomentsFeed, type FeedItem, type MomentsFeedProps } from './MomentsFeed';
export { MomentShape } from './MomentShape';
export { MomentsTimeline, type MomentsTimelineProps, type TimelineItem, type TimelineTick } from './MomentsTimeline';
export { PositionChart, type PositionChartProps, type PositionPoint } from './PositionChart';
export { RaceCard, RaceCardGrid, type RaceCardProps } from './RaceCard';
export { LapTimeText, PlacesText } from './RaceCells';
export { TrackMap, type TrackMapCar, type TrackMapCorner, type TrackMapMark, type TrackMapProps } from './TrackMap';
export { PassageList, type PassageRow } from './PassageList';
export { Temperatures, Weather, type WeatherValues } from './Weather';
export { VideoDialog, type VideoDialogProps } from './player/VideoDialog';
export { VideoOverlay, type OverlayRow, type VideoOverlayProps } from './player/VideoOverlay';
export { VideoPlayer, type VideoMoments, type VideoPlayerProps } from './player/VideoPlayer';
export { ProgressBar, type ProgressBarProps } from './ProgressBar';
export { GapText, PositionChange, Stat, StatRow, type StatProps } from './Stat';
export { VideoMenu, type VideoMenuProps } from './player/PlayerMenus';
