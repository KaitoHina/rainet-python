from modules.AI.BattleArray import battleArraies

def Evaluate(game: object) -> float:
  '''
  Fn -> Evaluation of different aspects

  Wn -> weighting of Fn

  score = W1*F1 + W2*F2 + ... + Wn*Fn
  '''
  score = 0
  return score

'''
enemy has 8 pieces
4 Link and 4 Virus
Prob of link -> 4/8 = 0.5
Prob of Virus -> 4/8 = 0.5

*   *   *   *   *   *   *   *
.5  .5  .5  .5  .5  .5  .5  .5

'''

def formation():
  AllPossible = battleArraies
  KnownPieces = 'lv??v?v?'
  Probs = []
  PossibleFormation = []
  for i in range(len(AllPossible)):
    Prob = 0
    same = 0
    for k in range(8):
      same += 1 if KnownPieces[k] == AllPossible[i][k] else 0
    Prob = same/8 * 100
    Probs.append(Prob)

  Possible = max(Probs)
  for i in range(len(Probs)):
    if Probs[i] == Possible: PossibleFormation.append(AllPossible[i])

  print(PossibleFormation)

formation()
