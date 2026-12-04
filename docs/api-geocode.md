# API de Géocodage

## Description

L'API de géocodage permet de convertir une adresse en coordonnées géographiques (latitude, longitude) en utilisant le service **Nominatim** d'OpenStreetMap.

## Endpoint

### GET `/api/geocode`

Géocode une adresse donnée et retourne ses coordonnées géographiques.

#### Paramètres de requête

| Paramètre | Type   | Obligatoire | Description |
|-----------|--------|-------------|-------------|
| `adresse` | string | Oui         | L'adresse à géocoder (ex: "10 rue de Rivoli Paris") |

#### Exemple de requête

```
GET /api/geocode?adresse=10%20rue%20de%20Rivoli%20Paris
```

Ou en JavaScript:
```javascript
const adresse = "10 rue de Rivoli Paris";
const response = await fetch(`/api/geocode?adresse=${encodeURIComponent(adresse)}`);
const data = await response.json();
```

#### Réponse réussie (200)

```json
{
  "latitude": 48.8554814,
  "longitude": 2.3604077,
  "nom_complet": "10, Rue de Rivoli, Quartier Saint-Gervais, Paris 4e Arrondissement, Paris, Île-de-France, France métropolitaine, 75004, France",
  "type": "house",
  "importance": 9.317235065227768e-05
}
```

#### Champs de réponse

| Champ | Type | Description |
|-------|------|-------------|
| `latitude` | number | Latitude du lieu (coordonnée Y) |
| `longitude` | number | Longitude du lieu (coordonnée X) |
| `nom_complet` | string | Nom complet du lieu (adresse formatée) |
| `type` | string | Type de lieu (house, amenity, road, etc.) |
| `importance` | number | Score d'importance du résultat (0 à 1) |

#### Erreurs

##### Adresse non trouvée (400)

```json
{
  "erreur": {
    "code": "ADRESSE_NON_TROUVEE",
    "message": "L'adresse 'adresse invalide' n'a pas pu être trouvée sur OpenStreetMap",
    "details": {
      "adresse": "adresse invalide"
    }
  }
}
```

##### Paramètre manquant (422)

```json
{
  "erreur": {
    "code": "REQUETE_INVALIDE",
    "message": "Requête invalide",
    "details": {
      "erreurs": [
        {
          "loc": ["query", "adresse"],
          "msg": "field required",
          "type": "value_error.missing"
        }
      ]
    }
  }
}
```

##### Service indisponible (503)

```json
{
  "erreur": {
    "code": "SERVICE_GEOCODE_INDISPONIBLE",
    "message": "Le service de géocodage est temporairement indisponible",
    "details": {}
  }
}
```

## Utilisation dans le frontend

### Exemple avec Fetch API

```javascript
async function geocodeAdresse(adresse) {
  try {
    const response = await fetch(`/api/geocode?adresse=${encodeURIComponent(adresse)}`);
    
    if (!response.ok) {
      const erreur = await response.json();
      console.error(`Erreur ${erreur.erreur.code}: ${erreur.erreur.message}`);
      return null;
    }
    
    const resultat = await response.json();
    console.log(`Latitude: ${resultat.latitude}, Longitude: ${resultat.longitude}`);
    return resultat;
  } catch (e) {
    console.error("Erreur lors du géocodage:", e);
    return null;
  }
}

// Utilisation
const point = await geocodeAdresse("10 rue de Rivoli Paris");
if (point) {
  // Afficher le point sur la carte, ajouter à une livraison, etc.
  map.setView([point.latitude, point.longitude]);
}
```

## Notes importantes

- **User-Agent** : L'API Nominatim demande un User-Agent; le backend en envoie automatiquement un.
- **Délai maximum** : La requête expire après 10 secondes.
- **Meilleur résultat** : Seul le premier résultat (le plus pertinent) est retourné.
- **Limites de taux** : Nominatim applique des limites d'utilisation; ne pas faire de requêtes simultanées massives.
- **Coordonnées** : Les coordonnées retournées sont au format standard WGS84 (latitude, longitude).

## Dépendances

- `requests>=2.31` : Bibliothèque Python pour faire les requêtes HTTP

