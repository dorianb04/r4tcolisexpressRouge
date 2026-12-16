# Images immuables de la release commune ; aucun secret ni identifiant de connexion.
# API et workers hors operations/tracking/loading-api : source bce347f3477191a122b08b26b3e6ebd1e98ce706.
# tracking : source b3dfae3ec1c9f075cd0e50e9a04ff2986678e066.
# suivi/tour : source d7f2b78321eeb9c94611a6f86b2f0cfa51e7be75.
# operations/terrain : source f7ff7502aaf43bf9341202aa376c984b650df1b1.
# loading-web : source 404d1a0697b0cfe065383c188682fe9e7fad89b0.
# loading-api : source 2f4c9c90c4898631a15ae461de87c0c03784e925.
# Utiliser apres dev.tfvars ; les parametres tenant restent fournis separement.
component_images = {
  "api"         = "crdevswcr4tclxp0f36.azurecr.io/r4t-api@sha256:23f219f42a969c7918d730e58d610d6619a133e54702fff117e6d2fb3a63a48f"
  "collector"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-collector@sha256:426acb8923bc21b9e77ee319b3da61deb29d13196f57e53179cd551cd8737a71"
  "identity"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-identity@sha256:21b36bc3322cd23ba055fe9140992d2d759684c7297da0614c349f7c854a7b03"
  "loading-api" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-api@sha256:f093cdab10c13fa4c093042b01d520baf4d4239b7c05af8fc841b6d433e7eb4e"
  "loading-web" = "crdevswcr4tclxp0f36.azurecr.io/r4t-loading-web@sha256:8a88aadbfa40dce13a77fc6d5b9f3e53a1410c9a8828997aa346e5dd837b2dd3"
  "migrator"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-migrator@sha256:78f446e3b06350a1fc0ebaa1a6c5b1acd68adac8fcbcf7848721502db816269e"
  "mobility"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-mobility@sha256:23760da2ab27cbad82390d43e11cd3b6bbdfc3c02c835038f7662d4885d242ef"
  "operations"  = "crdevswcr4tclxp0f36.azurecr.io/r4t-operations@sha256:50d0a9dd0ead84edd791a6daa2ce66398ea176d8dad92c946e0053b6c7eb0e66"
  "simulator"   = "crdevswcr4tclxp0f36.azurecr.io/r4t-simulator@sha256:d5eee893a0a43ab90b26809e61bf950612d4585948b04da81c4496036421cb92"
  "suivi"       = "crdevswcr4tclxp0f36.azurecr.io/r4t-suivi@sha256:59cd22109ebc9bf22219f5e89234fb76805b2d9f5ac09ac71a92d459b7973b24"
  "terrain"     = "crdevswcr4tclxp0f36.azurecr.io/r4t-terrain@sha256:c955d5a7511cd19809eb0a060c6ecbd46a042739441c0d496caefe0fa89042ff"
  "tour"        = "crdevswcr4tclxp0f36.azurecr.io/r4t-tour@sha256:601c904c0bcfeacc9acdea789c695fa759b377483465da8ecc36fe12aff66ddd"
  "tracking"    = "crdevswcr4tclxp0f36.azurecr.io/r4t-tracking@sha256:47bca2462f77fa48a565bf1e3e84669bc35689199c235a264bab213cc214f688"
}
