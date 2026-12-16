import type { GraphQLBackedConnector } from '@microsoft/rayfin-connector-fabric-graphql';
import type { ConnectorConfig } from '@microsoft/rayfin-connectors';

import { Camions } from './Camions.js';
import { Colis } from './Colis.js';
import { Entrepots } from './Entrepots.js';
import { Expediteurs } from './Expediteurs.js';
import { HistoriqueColis } from './HistoriqueColis.js';
import { R4tEvent } from './R4tEvent.js';
import { R4tIncident } from './R4tIncident.js';
import { R4tParcel } from './R4tParcel.js';
import { R4tPosition } from './R4tPosition.js';
import { R4tRoute } from './R4tRoute.js';
import { R4tTourAnswer } from './R4tTourAnswer.js';
import { R4tTourSnapshot } from './R4tTourSnapshot.js';
import { R4tTransfer } from './R4tTransfer.js';
import { TypologieClients } from './TypologieClients.js';

export { Camions } from './Camions.js';
export { Colis } from './Colis.js';
export { Entrepots } from './Entrepots.js';
export { Expediteurs } from './Expediteurs.js';
export { HistoriqueColis } from './HistoriqueColis.js';
export { R4tEvent } from './R4tEvent.js';
export { R4tIncident } from './R4tIncident.js';
export { R4tParcel } from './R4tParcel.js';
export { R4tPosition } from './R4tPosition.js';
export { R4tRoute } from './R4tRoute.js';
export { R4tTourAnswer } from './R4tTourAnswer.js';
export { R4tTourSnapshot } from './R4tTourSnapshot.js';
export { R4tTransfer } from './R4tTransfer.js';
export { TypologieClients } from './TypologieClients.js';

export const connectorConfig = {
  connector: 'fabric-sqldatabase',
  operations: ['read'],
  entities: { Camions, Colis, Entrepots, Expediteurs, HistoriqueColis, R4tEvent, R4tIncident, R4tParcel, R4tPosition, R4tRoute, R4tTourAnswer, R4tTourSnapshot, R4tTransfer, TypologieClients },
} as const satisfies ConnectorConfig;

export type ColisSchema = GraphQLBackedConnector<
  { Camions: typeof Camions; Colis: typeof Colis; Entrepots: typeof Entrepots; Expediteurs: typeof Expediteurs; HistoriqueColis: typeof HistoriqueColis; R4tEvent: typeof R4tEvent; R4tIncident: typeof R4tIncident; R4tParcel: typeof R4tParcel; R4tPosition: typeof R4tPosition; R4tRoute: typeof R4tRoute; R4tTourAnswer: typeof R4tTourAnswer; R4tTourSnapshot: typeof R4tTourSnapshot; R4tTransfer: typeof R4tTransfer; TypologieClients: typeof TypologieClients },
  typeof connectorConfig
>;
