import { authenticated, date, entity, text, uuid } from '@microsoft/rayfin-core';

// The tower keeps no business data in its own Rayfin DB: everything is read natively from
// R4TColisExpress through the `colis` connector. This entity only records sign-ins.
@entity()
@authenticated('read')
export class TourVisit {
  @uuid() id!: string;
  @text({ max: 200 }) subject!: string;
  @date() visitedAt!: Date;
}
