import { entity, date, int, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tParcel extends Source({ schema: 'dbo', table: 'r4t_parcel', primaryKey: ['id'] }) {
  @text({ max: 80 }) id!: string;
  @int({ optional: true, column: 'source_id' }) sourceId?: number;
  @text({ max: 80 }) warehouse!: string;
  @text({ max: 40 }) stage!: string;
  @text({ max: 40 }) condition!: string;
  @text({ max: 120 }) holder!: string;
  @text({ optional: true, max: 80 }) truck?: string;
  @text({ optional: true, max: 80 }) tour?: string;
  @text({ optional: true, column: 'last_tour', max: 80 }) lastTour?: string;
  @date({ optional: true, column: 'reference_eta' }) referenceEta?: Date;
  @date({ optional: true, column: 'contract_due' }) contractDue?: Date;
  @int() version!: number;
}
