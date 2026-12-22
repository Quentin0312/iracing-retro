// PROVISOIRE : remplacé par la brique du fil « Classer Mes courses par saison ».
import { formatDate } from './format';
export interface SeasonWeek { year: number; season: number; week: number; start: string; end: string }
export const seasonWeekKey = (w: SeasonWeek): string => `${w.year}-${w.season}-${w.week}`;
export const seasonWeekLabel = (w: SeasonWeek): string => `Saison ${w.season}, semaine ${w.week}`;
export const seasonWeekDate = (w: SeasonWeek): string => formatDate(new Date(`${w.start}T12:00:00`), 'day-month-year-long');
