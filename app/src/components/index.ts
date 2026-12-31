// Les composants de l'appli. Une page n'écrit ni couleur ni taille : elle assemble ces briques.
export { AppShell, type AppShellProps, type NavItem } from './AppShell';
export { AppVersion, type AppVersionProps } from './AppVersion';
export { Card, type CardProps } from './Card';
export {
  Chart,
  type ChartLabel,
  type ChartPoint,
  type ChartProps,
  type ChartReference,
  type ChartSeries,
  type ChartSign,
  type ChartX,
  type ChartXRow,
  type ChartY,
} from './Chart';
export { Button, Checkbox, PeriodSelect, SegmentedControl, Select, StarToggle, TextField, type CheckboxProps } from './Controls';
export { ConfirmDialog, type ConfirmDialogProps } from './ConfirmDialog';
export { CornerPlace, type CornerPlaceProps } from './CornerPlace';
export { DataTable, type Column, type DataTableProps } from './DataTable';
export { Dialog, type DialogProps } from './Dialog';
export { EmptyState } from './EmptyState';
export { Fact, Facts, type FactProps } from './Facts';
export { FilterMenu, type FilterMenuProps, type FilterOption } from './FilterMenu';
export { Icon, type IconName } from './Icon';
export { InfoTip } from './InfoTip';
export { LapSpread, type LapSpreadLap, type LapSpreadProps } from './LapSpread';
export { Grid, Inline, PageHeader, Section, Stack } from './Layout';
export { Legend, type LegendItem, type LegendMarker, type LegendTone } from './Legend';
export { ErrorBoundary } from './ErrorBoundary';
export { OfflineState } from './OfflineState';
export type { MomentFacts } from './MomentFacts';
export { MomentsFeed, type FeedItem, type MomentsFeedProps } from './MomentsFeed';
export { MomentShape } from './MomentShape';
export { PhoneFilters, type PhoneFiltersProps } from './PhoneFilters';
export { PlaceGapChart, type PlaceGap, type PlaceGapChartProps } from './PlaceGapChart';
export { PositionChart, type PositionChartProps, type PositionPoint } from './PositionChart';
export { RaceCard, RaceCardGrid, type RaceCardProps } from './RaceCard';
export { LapTimeText, MomentMarks, PlacesText } from './RaceCells';
export { SignIn, type SignInProps } from './SignIn';
export { TrackMap, type TrackMapCar, type TrackMapCorner, type TrackMapMark, type TrackMapProps } from './TrackMap';
export { PassageList, type PassageRow } from './PassageList';
export { VideoThumbButton } from './VideoThumb';
export { Weather, type WeatherValues } from './Weather';
export { DrivingMap, type DrivingMapProps, type WatchedPlace } from './driving/DrivingMap';
export { LapVideos, type LapToWatch, type LapVideosProps } from './driving/LapVideos';
export { VideoDialog, type VideoDialogProps } from './player/VideoDialog';
export { PcGate, type PcGateProps } from './player/PcGate';
export { MomentsLayer, type MomentsLayerProps } from './player/MomentsLayer';
export { RaceTower, type RaceTowerProps, type TowerRow } from './player/RaceTower';
export { VideoPlayer, type PlayerLayer, type VideoPlayerProps } from './player/VideoPlayer';
export { ProgressBar, type ProgressBarProps } from './ProgressBar';
export { GapText, PositionChange, Stat, StatRow, type StatProps } from './Stat';
