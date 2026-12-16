import { entity, date, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tIncident extends Source({ schema: 'dbo', table: 'r4t_incident', primaryKey: ['id'] }) {
  @text({ max: 160 }) id!: string;
  @text() payload!: string;
  @date({ column: 'recorded_at' }) recordedAt!: Date;
}
