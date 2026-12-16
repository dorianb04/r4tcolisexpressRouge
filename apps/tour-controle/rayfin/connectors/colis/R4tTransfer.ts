import { entity, date, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tTransfer extends Source({ schema: 'dbo', table: 'r4t_transfer', primaryKey: ['id'] }) {
  @text({ max: 36 }) id!: string;
  @text({ column: 'parcel_id', max: 80 }) parcelId!: string;
  @text({ max: 120 }) sender!: string;
  @text({ max: 80 }) destination!: string;
  @text({ optional: true, max: 80 }) tour?: string;
  @date({ optional: true, column: 'received_at' }) receivedAt?: Date;
}
