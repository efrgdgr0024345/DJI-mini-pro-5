<?php
declare(strict_types=1);

namespace SurveyPlanner;

function check(bool $ok, string $message): void
{
    if (!$ok) {
        throw new \InvalidArgumentException($message);
    }
}

function number(mixed $n, float $lo, float $hi): float
{
    check((is_int($n) || is_float($n)) && $n >= $lo && $n <= $hi, "Expected number in [$lo, $hi]");
    return $n;
}

function cross(array $a, array $b, array $c): float
{
    return ($b[0]-$a[0])*($c[1]-$a[1]) - ($b[1]-$a[1])*($c[0]-$a[0]);
}

function intersects(array $a, array $b, array $c, array $d): bool
{
    foreach ([0, 1] as $i) {
        if (max(min($a[$i], $b[$i]), min($c[$i], $d[$i])) >
            min(max($a[$i], $b[$i]), max($c[$i], $d[$i]))) {
            return false;
        }
    }
    return cross($a,$b,$c) * cross($a,$b,$d) <= 0 &&
           cross($c,$d,$a) * cross($c,$d,$b) <= 0;
}

// Half-open edge test counts shared vertices once. Even/odd pairs subtract holes.
function spans(array $rings, float $y): array
{
    $xs = [];
    foreach ($rings as $ring) {
        for ($i=1; $i<count($ring); ++$i) {
            [$u,$v] = $ring[$i-1];
            [$x,$w] = $ring[$i];
            if (($v > $y) !== ($w > $y)) {
                $xs[] = $u + ($y-$v)*($x-$u)/($w-$v);
            }
        }
    }
    sort($xs, SORT_NUMERIC);
    return array_chunk($xs, 2);
}

function inside(array $ring, array $point): bool
{
    foreach (spans([$ring], $point[1]) as [$left,$right]) {
        if ($point[0] > $left && $point[0] < $right) {
            return true;
        }
    }
    return false;
}

function validateTopology(array $rings): void
{
    $edges = [];
    foreach ($rings as $k=>$ring) {
        $last = count($ring)-1;
        check($last >= 3 && $ring[0] === $ring[$last], 'Expected closed polygon rings');
        for ($i=0; $i<$last; ++$i) {
            [$a,$b] = [$ring[$i],$ring[$i+1]];
            check($a !== $b, 'Repeated vertex');
            $c = $ring[($i+2)%$last];
            if (cross($a,$b,$c) == 0) {
                check(!intersects($a,$b,$c,$c) && !intersects($b,$c,$a,$a), 'Overlapping edges');
            }
            foreach ($edges as [$r,$j,$p,$q]) {
                if ($r === $k && ($j === $i-1 || ($j === 0 && $i === $last-1))) {
                    continue;
                }
                check(!intersects($a,$b,$p,$q), 'Intersecting edges');
            }
            $edges[] = [$k,$i,$a,$b];
        }
        if ($k > 0) {
            check(inside($rings[0], $ring[0]), 'Exclusion outside site');
            for ($j=1; $j<$k; ++$j) {
                check(!inside($rings[$j], $ring[0]) && !inside($ring, $rings[$j][0]), 'Nested exclusions');
            }
        }
    }
}

function project(array $survey, int $vertexLimit=512): array
{
    $origin = $survey['takeoff'] ?? [];
    check(is_array($origin) && array_is_list($origin) && count($origin) === 3, 'Expected takeoff lon,lat,AHD');
    $lon = number($origin[0], -180, 180);
    $lat = number($origin[1], -80, 80);
    number($origin[2], -500, 9000);
    $east = 111320*cos(deg2rad($lat));
    $north = 111320;
    $inverse = fn($x,$y) => [$lon+$x/$east,$lat+$y/$north];
    $geometry = $survey['geometry'] ?? [];
    $input = $geometry['coordinates'] ?? [];
    check(($geometry['type'] ?? null) === 'Polygon' && is_array($input) && array_is_list($input) && $input, 'Expected Polygon');
    $rings = [];
    $vertices = 0;
    foreach ($input as $ring) {
        check(is_array($ring) && array_is_list($ring), 'Expected ring');
        $row = [];
        foreach ($ring as $p) {
            check(++$vertices <= $vertexLimit && is_array($p) && array_is_list($p) && count($p) === 2, "Expected <=$vertexLimit lon,lat vertices");
            $x = (number($p[0],-180,180)-$lon)*$east;
            $y = (number($p[1],-80,80)-$lat)*$north;
            check(hypot($x,$y) <= 2000, 'Synthetic site exceeds 2 km radius');
            $row[] = [$x,$y];
        }
        $rings[] = $row;
    }
    validateTopology($rings);
    return [$rings,$inverse];
}

// Audit an independent lattice of samples, including short spans at irregular edges.
function audit(array $rings, array $boxes, callable $inverse, float $bottom, float $top): array
{
    $samples = $missed = 0;
    $gaps = [];
    $rows = ceil(($top-$bottom)/5);
    for ($r=0; $r<$rows; ++$r) {
        $y = $bottom+($r+0.5)*($top-$bottom)/$rows;
        $active = array_filter($boxes, fn($b) => $b[1] <= $y && $y <= $b[3]);
        foreach (spans($rings,$y) as [$a,$b]) {
            $n = ceil(($b-$a)/5);
            for ($i=0; $i<$n; ++$i) {
                ++$samples;
                $x = $a+($i+0.5)*($b-$a)/$n;
                foreach ($active as [$l,,$h]) {
                    if ($l <= $x && $x <= $h) {
                        continue 2;
                    }
                }
                if (++$missed <= 100) {
                    $gaps[] = $inverse($x,$y);
                }
            }
        }
    }
    return ['samples'=>$samples, 'missed'=>$missed, 'gaps'=>$gaps];
}
