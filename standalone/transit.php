<?php
declare(strict_types=1);
namespace StandaloneSurvey;

use function SurveyPlanner\{check, inside, intersects};

// Horizontal preview only. Plot exteriors may be crossed during transit.
// Treat every interior ring in the assessment as an exclusion, even in solo view.
final class TransitPlanner
{
    private array $holes = [];
    private float $east;
    private int $budget = 4000000;

    public function __construct(array $plots)
    {
        $this->east = 111320*cos(deg2rad($plots[0]['routes'][0][0][1]));
        foreach ($plots as $plot) {
            foreach ($plot['polygons'] as $poly) {
                foreach (array_slice($poly,1) as $ring) {
                    $xs = array_column($ring,0);
                    $ys = array_column($ring,1);
                    $this->holes[] = [min($xs),min($ys),max($xs),max($ys),$ring];
                }
            }
        }
    }

    private function metres(array $a, array $b): float
    {
        return hypot(($a[0]-$b[0])*$this->east, ($a[1]-$b[1])*111320);
    }

    private function blocker(array $a, array $b): ?int
    {
        $left = min($a[0],$b[0]);
        $right = max($a[0],$b[0]);
        $bottom = min($a[1],$b[1]);
        $top = max($a[1],$b[1]);
        foreach ($this->holes as $index=>[$west,$south,$east,$north,$ring]) {
            if (--$this->budget<0) throw new \InvalidArgumentException('Complex exclusions. Split this assessment.');
            if ($left>$east || $right<$west || $bottom>$north || $top<$south) continue;
            $this->budget -= count($ring);
            if (inside($ring,$a)) return $index;
            for ($i=1; $i<count($ring); $i++) {
                if (intersects($a,$b,$ring[$i-1],$ring[$i])) return $index;
            }
        }
        return null;
    }

    // Grow a visibility graph around blocking holes. Restart the shortest-path
    // search when new corners appear so previously visited nodes can reach them.
    private function link(array $start, array $end): array
    {
        $nodes = [$start,$end];
        $expanded = [];
        $edges = [];
        do {
            $added = false;
            $dist = [0=>0.0];
            $prev = $seen = [];
            while ($dist) {
                $u = array_search(min($dist),$dist,true);
                if ($u===1) {
                    $line = [$end];
                    while ($u!==0) {
                        $u = $prev[$u];
                        $line[] = $nodes[$u];
                    }
                    return array_reverse($line);
                }
                $cost = $dist[$u];
                unset($dist[$u]);
                $seen[$u] = true;
                foreach ($nodes as $v=>$point) {
                    if (isset($seen[$v])) continue;
                    $edge = min($u,$v).'-'.max($u,$v);
                    $hit = $edges[$edge] ??= ($this->blocker($nodes[$u],$point) ?? -1);
                    if ($hit!==-1) {
                        if (!isset($expanded[$hit])) {
                            $expanded[$hit] = true;
                            [$w,$s,$e,$n] = $this->holes[$hit];
                            // A small geometric offset avoids touching the ring.
                            // It is not an aircraft clearance or a terrain model.
                            foreach ([$w-1/$this->east,$e+1/$this->east] as $x) {
                                foreach ([$s-1/111320,$n+1/111320] as $y) {
                                    $nodes[] = [$x,$y];
                                }
                            }
                            check(count($nodes)<=130,'Too many obstacles for a transit. Split the assessment.');
                            $added = true;
                        }
                        continue;
                    }
                    $candidate = $cost+$this->metres($nodes[$u],$point);
                    if ($candidate<($dist[$v]??INF)) {
                        $dist[$v] = $candidate;
                        $prev[$v] = $u;
                    }
                }
            }
        } while ($added);
        throw new \InvalidArgumentException('Could not connect routes around exclusions. Review or split these plots.');
    }

    public function homeLegs(array $plot, array $home): array
    {
        $routes = $plot['routes'];
        $last = $routes[array_key_last($routes)];
        return ['outbound'=>$this->link($home,$routes[0][0]),
                'inbound'=>$this->link($last[array_key_last($last)],$home)];
    }

    public function connect(array $plots, ?array $home=null): array
    {
        $last = $home;
        $ordered = [];
        // Keep each plot together. Begin at the first imported run, then choose
        // the nearest remaining endpoint and reverse that run when appropriate.
        while ($plots) {
            $active = null;
            $runs = $transits = [];
            do {
                $best = INF;
                foreach ($plots as $key=>$plot) {
                    if ($active!==null && $active!==$key) continue;
                    foreach ($plot['routes'] as $i=>$line) {
                        foreach ([0,array_key_last($line)] as $end) {
                            $distance = $last===null ? 0 : $this->metres($last,$line[$end]);
                            if ($distance<$best) {
                                $best = $distance;
                                [$chosen,$index,$reverse] = [$key,$i,$end!==0];
                            }
                        }
                    }
                }
                $active = $chosen;
                $line = $plots[$active]['routes'][$index];
                unset($plots[$active]['routes'][$index]);
                if ($reverse) $line = array_reverse($line);
                for ($i=1; $i<count($line); $i++) {
                    check($this->blocker($line[$i-1],$line[$i])===null,
                        'Survey crosses an exclusion. Check overlapping plots.');
                }
                $transits[] = (!$ordered && !$runs) ? [] : $this->link($last,$line[0]);
                $runs[] = $line;
                $last = $line[array_key_last($line)];
            } while ($plots[$active]['routes']);
            $plot = $plots[$active];
            unset($plots[$active]);
            $plot['routes'] = $runs;
            $plot['transits'] = $transits;
            $ordered[] = $plot;
        }
        return $ordered;
    }
}
