<?php
declare(strict_types=1);
namespace StandaloneSurvey;

use function SurveyPlanner\{check, number, kmz};

// Recompute the path on the server. Never accept raw waypoint commands or XML.
function missionPath(array $plan, mixed $selection): array
{
    check(isset($plan['launch']),'Set the planned launch point on the map.');
    check(is_int($selection) && ($selection===-1 || isset($plan['plots'][$selection])), 'Unknown plot.');
    $plots = $selection===-1 ? $plan['plots'] : [$plan['plots'][$selection]];
    $path = [$plan['launch']];
    $append = static function(array $leg) use (&$path): void {
        check(count($leg)>=2 && $leg[0]===$path[array_key_last($path)],'Disconnected route.');
        foreach (array_slice($leg,1) as $point) {
            if ($point!==$path[array_key_last($path)]) $path[]=$point;
        }
    };
    $append($plots[0]['outbound']);
    foreach ($plots as $k=>$plot) {
        foreach ($plot['routes'] as $i=>$run) {
            if ($k || $i) $append($plot['transits'][$i]);
            $append($run);
        }
    }
    $append($plots[array_key_last($plots)]['inbound']);
    check($path[0]===$path[array_key_last($path)],'Missing return leg.');
    // The last straight leg back to waypoint zero is the native finish action.
    array_pop($path);
    check(count($path)>=2,'At least two distinct waypoints are required.');
    return $path;
}

function missionDistance(array $a, array $b): float
{
    return 111320*hypot(($a[0]-$b[0])*cos(deg2rad(($a[1]+$b[1])/2)), $a[1]-$b[1]);
}

// Match the reference's reachPoint gimbal layout. No shutter command was present.
function gimbalAction(int $start, bool $initial): string
{
    $end = $initial ? $start : $start+1;
    $id = $initial ? 1 : $start+2;
    $func = $initial ? 'gimbalRotate' : 'gimbalEvenlyRotate';
    $args = $initial ? '<wpml:gimbalHeadingYawBase>aircraft</wpml:gimbalHeadingYawBase>'.
        '<wpml:gimbalRotateMode>absoluteAngle</wpml:gimbalRotateMode><wpml:gimbalPitchRotateEnable>1</wpml:gimbalPitchRotateEnable>' : '';
    $args .= '<wpml:gimbalPitchRotateAngle>-90</wpml:gimbalPitchRotateAngle>';
    if ($initial) $args .= '<wpml:gimbalRollRotateEnable>1</wpml:gimbalRollRotateEnable>';
    $args .= '<wpml:gimbalRollRotateAngle>0</wpml:gimbalRollRotateAngle>';
    if ($initial) $args .= '<wpml:gimbalYawRotateEnable>0</wpml:gimbalYawRotateEnable><wpml:gimbalYawRotateAngle>0</wpml:gimbalYawRotateAngle>'.
        '<wpml:gimbalRotateTimeEnable>0</wpml:gimbalRotateTimeEnable><wpml:gimbalRotateTime>0</wpml:gimbalRotateTime>';
    return <<<XML
    <wpml:actionGroup>
      <wpml:actionGroupId>$id</wpml:actionGroupId>
      <wpml:actionGroupStartIndex>$start</wpml:actionGroupStartIndex>
      <wpml:actionGroupEndIndex>$end</wpml:actionGroupEndIndex>
      <wpml:actionGroupMode>parallel</wpml:actionGroupMode>
      <wpml:actionTrigger><wpml:actionTriggerType>reachPoint</wpml:actionTriggerType></wpml:actionTrigger>
      <wpml:action><wpml:actionId>$id</wpml:actionId>
        <wpml:actionActuatorFunc>$func</wpml:actionActuatorFunc>
        <wpml:actionActuatorFuncParam>$args<wpml:payloadPositionIndex>0</wpml:payloadPositionIndex></wpml:actionActuatorFuncParam>
      </wpml:action>
    </wpml:actionGroup>
    XML;
}

function missionArchive(array $plan, array $body, string $dir): string
{
    $height = number($body['height']??null,10,120);
    $highest = number($body['highest']??null,0,110);
    check($height-$highest>=10,'Allow at least 10 m above the entered high point. Review actual clearance separately.');
    $path = missionPath($plan,$body['selection']??-1);
    $count = count($path);
    $header = '<?xml version="1.0" encoding="UTF-8"?>'.
        '<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:wpml="http://www.uav.com/wpmz/1.0.2"><Document>';
    $footer = '</Document></kml>';
    $time = (int)floor(microtime(true)*1000);
    $config = <<<'XML'
    <wpml:missionConfig>
      <wpml:flyToWaylineMode>safely</wpml:flyToWaylineMode>
      <wpml:finishAction>gotoFirstWaypoint</wpml:finishAction>
      <wpml:exitOnRCLost>executeLostAction</wpml:exitOnRCLost>
      <wpml:executeRCLostAction>goBack</wpml:executeRCLostAction>
      <wpml:globalTransitionalSpeed>4</wpml:globalTransitionalSpeed>
      <wpml:droneInfo><wpml:droneEnumValue>68</wpml:droneEnumValue><wpml:droneSubEnumValue>0</wpml:droneSubEnumValue></wpml:droneInfo>
    </wpml:missionConfig>
    XML;
    $template = $header."<wpml:author>Survey Desk</wpml:author><wpml:createTime>$time</wpml:createTime>".
        "<wpml:updateTime>$time</wpml:updateTime>".$config.$footer;
    $points = '';
    $distance = 0;
    foreach ($path as $i=>[$lon,$lat]) {
        $next = $path[($i+1)%$count];
        $distance += missionDistance($path[$i],$next);
        $heading = round(rad2deg(atan2(($next[0]-$lon)*cos(deg2rad($lat)),$next[1]-$lat)),2);
        $enabled = ($i===0 || $i===$count-1) ? 1 : 0;
        $actions = $i===0 ? gimbalAction(0,true) : '';
        if ($i<$count-1) $actions .= gimbalAction($i,false);
        // Stop at vertices to avoid deliberately rounding an exclusion corner.
        $points .= <<<XML
        <Placemark>
          <Point><coordinates>$lon,$lat</coordinates></Point>
          <wpml:index>$i</wpml:index>
          <wpml:executeHeight>$height</wpml:executeHeight>
          <wpml:waypointSpeed>4</wpml:waypointSpeed>
          <wpml:waypointHeadingParam>
            <wpml:waypointHeadingMode>smoothTransition</wpml:waypointHeadingMode>
            <wpml:waypointHeadingAngle>$heading</wpml:waypointHeadingAngle>
            <wpml:waypointPoiPoint>0,0,0</wpml:waypointPoiPoint>
            <wpml:waypointHeadingAngleEnable>$enabled</wpml:waypointHeadingAngleEnable>
            <wpml:waypointHeadingPathMode>followBadArc</wpml:waypointHeadingPathMode>
            <wpml:waypointHeadingPoiIndex>0</wpml:waypointHeadingPoiIndex>
          </wpml:waypointHeadingParam>
          <wpml:waypointTurnParam>
            <wpml:waypointTurnMode>toPointAndStopWithContinuityCurvature</wpml:waypointTurnMode>
            <wpml:waypointTurnDampingDist>0</wpml:waypointTurnDampingDist>
          </wpml:waypointTurnParam>
          <wpml:useStraightLine>1</wpml:useStraightLine>
          $actions
          <wpml:waypointGimbalHeadingParam>
            <wpml:waypointGimbalPitchAngle>0</wpml:waypointGimbalPitchAngle>
            <wpml:waypointGimbalYawAngle>0</wpml:waypointGimbalYawAngle>
          </wpml:waypointGimbalHeadingParam>
        </Placemark>
        XML;
    }
    $duration = round($distance/4,1);
    $distance = round($distance,2);
    $folder = '<Folder><wpml:templateId>0</wpml:templateId><wpml:executeHeightMode>relativeToStartPoint</wpml:executeHeightMode>'.
        "<wpml:waylineId>0</wpml:waylineId><wpml:distance>$distance</wpml:distance><wpml:duration>$duration</wpml:duration>".
        '<wpml:autoFlightSpeed>2.5</wpml:autoFlightSpeed>'.$points.'</Folder>';
    return kmz(['wpmz/template.kml'=>$template,'wpmz/waylines.wpml'=>$header.$config.$folder.$footer],$dir,\ZipArchive::CM_DEFLATE);
}
