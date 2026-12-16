# Images immuables de la release commune ; aucun secret ni identifiant de connexion.
# API et workers hors tracking/loading-api : source bce347f3477191a122b08b26b3e6ebd1e98ce706.
# tracking : source b3dfae3ec1c9f075cd0e50e9a04ff2986678e066.
# suivi/tour/terrain : source c7ffe3791b3b441f3daa80733c4ff9e56ce88793.
# loading-api : source 5d05ed162b3be1eae1832737678a7bbb7fc68f89.
# loading-web : source 63757d53332cbf08c55f549064bdfca21440a3c8.
# Utiliser apres dev.tfvars ; les parametres tenant restent fournis separement.
component_images = {
  "api"         = "crdevswcr4tclxp0f36.azurecr.io/r4t-api@sha256:23f219f42a969c7918d730e58d610d6619a133e54702fff117e6d2fb3a63a48f"
  "collector"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-collector@sha256:426acb8923bc21b9e77ee319b3da61deb29d13196f57e53179cd551cd8737a71"
  "identity"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-identity@sha256:21b36bc3322cd23ba055fe9140992d2d759684c7297da0614c349f7c854a7b03"
  "loading-api" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-api@sha256:0b012804ae6485a6c3409c4b6f7ec549c5b2cf9212894b3088c5303d4d1b48a5"
  "loading-web" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-web@sha256:8c8fa3fc08490214e8fc210da586ccc77c0c464add94100badc94b307f13cf64"
  "migrator"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-migrator@sha256:78f446e3b06350a1fc0ebaa1a6c5b1acd68adac8fcbcf7848721502db816269e"
  "mobility"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-mobility@sha256:23760da2ab27cbad82390d43e11cd3b6bbdfc3c02c835038f7662d4885d242ef"
  "operations"  = "crdevswcr4tclxp0f36.azurecr.io/r4t-operations@sha256:a4f8614103050fd6af60e1b2c2f240df6d3a72f65111bc91ab690b8d92ddc957"
  "simulator"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-simulator@sha256:d5eee893a0a43ab90b26809e61bf950612d4585948b04da81c4496036421cb92"
  "suivi"       = "crdevswcr4tclxp0f36.azurecr.io/r4t-suivi@sha256:13d3669b48577d0f1265b7dea9cc8f619c3a2162aa7a6ecf457c68b3f53ed50b"
  "terrain"     = "crdevswcr4tclxp0f36.azurecr.io/r4t-terrain@sha256:051b338c9151aec138b80406cd5f9f0f7124887a7a67724daf46d19e5918ca7d"
  "tour"        = "crdevswcr4tclxp0f36.azurecr.io/r4t-tour@sha256:ed75364c71e6552d449238332e29d12696071634113a1c23601620c6bf0253f2"
  "tracking"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-tracking@sha256:47bca2462f77fa48a565bf1e3e84669bc35689199c235a264bab213cc214f688"
}
