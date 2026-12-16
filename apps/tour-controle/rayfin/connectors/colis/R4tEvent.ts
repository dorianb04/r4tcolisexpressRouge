import { entity, date, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tEvent extends Source({ schema: 'dbo', table: 'r4t_event', primaryKey: ['id'] }) {
  @text({ max: 120 }) id!: string;
  @text({ column: 'parcel_id', max: 80 }) parcelId!: string;
  @text({ max: 40 }) action!: string;
  @text({ max: 80 }) actor!: string;
  @date({ column: 'occurred_at' }) occurredAt!: Date;
  @date({ column: 'recorded_at' }) recordedAt!: Date;
}
