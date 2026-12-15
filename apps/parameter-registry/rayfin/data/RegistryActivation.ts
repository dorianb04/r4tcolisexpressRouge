import { authenticated, date, entity, int, text, uuid } from '@microsoft/rayfin-core';

@entity()
@authenticated('read')
export class RegistryActivation {
  @uuid() id!: string;
  @int({ unique: true }) revision!: number;
  @uuid() policyId!: string;
  @date() activatedAt!: Date;
  @text({ max: 200 }) actor!: string;
  @text({ max: 1000 }) reason!: string;
}
