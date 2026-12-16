# Images immuables de la release commune ; aucun secret ni identifiant de connexion.
# API et workers : source bce347f3477191a122b08b26b3e6ebd1e98ce706.
# suivi/tour/terrain/loading-web : source c7ffe3791b3b441f3daa80733c4ff9e56ce88793.
# Utiliser apres dev.tfvars ; les parametres tenant restent fournis separement.
component_images = {
  "api"         = "crdevswcr4tclxp0f36.azurecr.io/r4t-api@sha256:23f219f42a969c7918d730e58d610d6619a133e54702fff117e6d2fb3a63a48f"
  "collector"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-collector@sha256:426acb8923bc21b9e77ee319b3da61deb29d13196f57e53179cd551cd8737a71"
  "identity"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-identity@sha256:21b36bc3322cd23ba055fe9140992d2d759684c7297da0614c349f7c854a7b03"
  "loading-api" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-api@sha256:56f49540ad0ec91a6b16b93427594a57ca598f0c0ff764d9d9cad2ec541603ef"
  "loading-web" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-web@sha256:da786cd1657ef557733c837c1a5ed0f9bbc74ab5fc2a3ba5e7f7159fc642875d"
  "migrator"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-migrator@sha256:78f446e3b06350a1fc0ebaa1a6c5b1acd68adac8fcbcf7848721502db816269e"
  "mobility"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-mobility@sha256:23760da2ab27cbad82390d43e11cd3b6bbdfc3c02c835038f7662d4885d242ef"
  "operations"  = "crdevswcr4tclxp0f36.azurecr.io/r4t-operations@sha256:a4f8614103050fd6af60e1b2c2f240df6d3a72f65111bc91ab690b8d92ddc957"
  "simulator"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-simulator@sha256:d5eee893a0a43ab90b26809e61bf950612d4585948b04da81c4496036421cb92"
  "suivi"       = "crdevswcr4tclxp0f36.azurecr.io/r4t-suivi@sha256:13d3669b48577d0f1265b7dea9cc8f619c3a2162aa7a6ecf457c68b3f53ed50b"
  "terrain"     = "crdevswcr4tclxp0f36.azurecr.io/r4t-terrain@sha256:051b338c9151aec138b80406cd5f9f0f7124887a7a67724daf46d19e5918ca7d"
  "tour"        = "crdevswcr4tclxp0f36.azurecr.io/r4t-tour@sha256:ed75364c71e6552d449238332e29d12696071634113a1c23601620c6bf0253f2"
  "tracking"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-tracking@sha256:88d0e97efc29d98ab706aace42890deb62a54b0a1a88587f7fe3fa72a0b2f04b"
}
