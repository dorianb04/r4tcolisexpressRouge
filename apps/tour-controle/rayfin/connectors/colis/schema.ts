import type { GraphQLBackedConnector } from '@microsoft/rayfin-connector-fabric-graphql';
import type { ConnectorConfig } from '@microsoft/rayfin-connectors';

import { Camions } from './Camions.js';
import { Colis } from './Colis.js';
import { Entrepots } from './Entrepots.js';
import { Expediteurs } from './Expediteurs.js';
import { HistoriqueColis } from './HistoriqueColis.js';
import { R4tIncident } from './R4tIncident.js';
import { R4tTourAnswer } from './R4tTourAnswer.js';
import { R4tTourSnapshot } from './R4tTourSnapshot.js';
import { TypologieClients } from './TypologieClients.js';

export { Camions } from './Camions.js';
export { Colis } from './Colis.js';
export { Entrepots } from './Entrepots.js';
export { Expediteurs } from './Expediteurs.js';
export { HistoriqueColis } from './HistoriqueColis.js';
export { R4tIncident } from './R4tIncident.js';
export { R4tTourAnswer } from './R4tTourAnswer.js';
export { R4tTourSnapshot } from './R4tTourSnapshot.js';
export { TypologieClients } from './TypologieClients.js';

export const connectorConfig = {
  connector: 'fabric-sqldatabase',
  operations: ['read'],
  entities: { Camions, Colis, Entrepots, Expediteurs, HistoriqueColis, R4tIncident, R4tTourAnswer, R4tTourSnapshot, TypologieClients },
} as const satisfies ConnectorConfig;

export type ColisSchema = GraphQLBackedConnector<
  { Camions: typeof Camions; Colis: typeof Colis; Entrepots: typeof Entrepots; Expediteurs: typeof Expediteurs; HistoriqueColis: typeof HistoriqueColis; R4tIncident: typeof R4tIncident; R4tTourAnswer: typeof R4tTourAnswer; R4tTourSnapshot: typeof R4tTourSnapshot; TypologieClients: typeof TypologieClients },
  typeof connectorConfig
>;
