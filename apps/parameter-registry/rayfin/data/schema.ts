import { RegistryPolicy } from './RegistryPolicy.js';
import { RegistryActivation } from './RegistryActivation.js';

export type AppSchema = {
  RegistryPolicy: RegistryPolicy;
  RegistryActivation: RegistryActivation;
};

export const schema = [RegistryPolicy, RegistryActivation];
