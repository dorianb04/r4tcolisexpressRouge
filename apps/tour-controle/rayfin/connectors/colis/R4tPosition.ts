import { entity, boolean, date, decimal, int, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read'])
@entity()
export class R4tPosition extends Source({ schema: 'dbo', table: 'r4t_position', primaryKey: ['id'] }) {
  @text({ max: 36 }) id!: string;
  @text({ max: 80 }) tour!: string;
  @text({ max: 80 }) truck!: string;
  @int() sequence!: number;
  @decimal() latitude!: number;
  @decimal() longitude!: number;
  @date({ column: 'occurred_at' }) occurredAt!: Date;
  @date() eta!: Date;
  @boolean() simulated!: boolean;
}
