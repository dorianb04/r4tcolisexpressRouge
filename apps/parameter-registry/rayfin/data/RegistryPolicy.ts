import { authenticated, date, entity, text, uuid } from '@microsoft/rayfin-core';

@entity()
@authenticated('read')
export class RegistryPolicy {
  @uuid() id!: string;
  @text({ min: 1, max: 100, unique: true }) version!: string;
  @text({ max: 4000 }) payload!: string;
  @text({ max: 64 }) sha256!: string;
  @date() createdAt!: Date;
  @text({ max: 200 }) actor!: string;
  @text({ max: 1000 }) provenance!: string;
}
