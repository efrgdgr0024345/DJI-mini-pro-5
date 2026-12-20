<?php
declare(strict_types=1);

namespace SurveyDesk;

use RuntimeException;

/** Server-side adapter for trusted PHP applications. Use a fixed administrator-configured URL. */
final class SurveyClient
{
    private \CurlHandle $http;
    private string $csrf;

    public function __construct(private readonly string $url, string $pin)
    {
        $parts = parse_url($url);
        if (!$parts || !isset($parts['host']) || !str_ends_with($parts['path']??'', '/loader.php')
            || isset($parts['user']) || isset($parts['query']) || isset($parts['fragment'])
            || str_contains($url, '\\')
            || (($parts['scheme']??'') !== 'https' &&
                !(($parts['scheme']??'') === 'http' && in_array($parts['host'], ['127.0.0.1','localhost'], true)))) {
            throw new RuntimeException('Expected an HTTPS loader.php URL');
        }
        $this->http = curl_init();
        $this->csrf = $this->request('session')['csrf'];
        $this->csrf = $this->request('login', [], ['pin'=>$pin])['csrf'];
    }

    private function request(string $action, array $params=[], ?array $body=null, bool $binary=false): array|string
    {
        $headers = ['Accept: '.($binary?'*/*':'application/json')];
        // curl_reset preserves the in-memory cookie jar. Never follow redirects carrying credentials.
        curl_reset($this->http);
        curl_setopt_array($this->http, [
            CURLOPT_URL=>$this->url.'?'.http_build_query(['api'=>'v1','action'=>$action]+$params),
            CURLOPT_COOKIEFILE=>'', CURLOPT_RETURNTRANSFER=>true, CURLOPT_TIMEOUT=>60,
            CURLOPT_CONNECTTIMEOUT=>10, CURLOPT_FOLLOWLOCATION=>false,
        ]);
        if ($body!==null) {
            $headers[]='Content-Type: application/json';
            $headers[]='X-CSRF-Token: '.$this->csrf;
            curl_setopt($this->http,CURLOPT_POSTFIELDS,json_encode($body,JSON_THROW_ON_ERROR));
        }
        curl_setopt($this->http,CURLOPT_HTTPHEADER,$headers);
        $content=curl_exec($this->http);
        $status=curl_getinfo($this->http,CURLINFO_HTTP_CODE);
        if ($status!==200 || $content===false) {
            $code=json_decode((string)$content,true)['code']??'REQUEST_FAILED';
            throw new RuntimeException('Survey API '.$code, $status);
        }
        return $binary ? $content : json_decode($content,true,64,JSON_THROW_ON_ERROR);
    }

    public function create(string $name, array $options): array
    {
        return $this->request('create',[],['name'=>$name]+$options);
    }

    public function projects(): array
    {
        return $this->request('list')['projects'];
    }

    public function load(string $id): array
    {
        return $this->request('load', compact('id'));
    }

    public function download(string $id, string $part): string
    {
        $plan=$this->load($id)['plan'];
        foreach ($plan['parts'] as $item) {
            if ($item['part_id']===$part) {
                $bytes=$this->request('download',compact('id','part'),null,true);
                if (hash('sha256',$bytes)!==$item['sha256']) throw new RuntimeException('Mission mismatch');
                return $bytes;
            }
        }
        throw new RuntimeException('Unknown part');
    }

    public function upload(string $id, string $png, array $metadata): array
    {
        return $this->request('upload', compact('id'),
            ['png'=>base64_encode($png),'sha256'=>hash('sha256',$png),'metadata'=>$metadata]);
    }

    public function published(string $id): string
    {
        $job=$this->load($id);
        if ($job['state']!=='published') throw new RuntimeException('Awaiting approval',403);
        $bytes=$this->request('published',compact('id'),null,true);
        if (hash('sha256',$bytes)!==$job['result']['sha256']) throw new RuntimeException('Layer mismatch');
        return $bytes;
    }

    public function logout(): void
    {
        $this->request('logout',[],[]);
    }
}
