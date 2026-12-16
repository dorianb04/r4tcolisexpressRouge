import { entity, date, decimal, int, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tRoute extends Source({ schema: 'dbo', table: 'r4t_route', primaryKey: ['id'] }) {
  @text({ max: 80 }) id!: string;
  @text({ max: 80 }) truck!: string;
  @text() geometry!: string;
  @int({ column: 'duration_seconds' }) durationSeconds!: number;
  @text({ max: 30 }) source!: string;
  @date({ optional: true, column: 'started_at' }) startedAt?: Date;
  @date({ optional: true, column: 'completed_at' }) completedAt?: Date;
  @date({ optional: true, column: 'hold_until' }) holdUntil?: Date;
  @decimal({ column: 'progress_seconds' }) progressSeconds!: number;
  @int({ column: 'delay_seconds' }) delaySeconds!: number;
  @int() version!: number;
}
