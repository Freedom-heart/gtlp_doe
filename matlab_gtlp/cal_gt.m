%% 1. get DEP
clear
close all 
addpath('function_analysis\')
datapath = '.\20241029\';
gt_filename = 'gt-50-f-40-N-1-dwl*';
dep_name = '1029_dwl_N20';
dep_filepath = '.\gt_depth\';


gt_file = dir([datapath,gt_filename]);
gt_filename = gt_file(1).name

N=20;
% N = 35;
direction = 1; % 正序
marker_pos = [1,1]; % 有marker
% width in pixel to avg.
width_of_AOI = 5;

filename = [datapath,gt_filename];

data = readmatrix(filename);
x = data(25:end,1);
z = data(25:end,2);
dx = x(2)-x(1);

clear data



% get gt curve
[dep_list_tmp] = get_gt(x,z,N,direction,marker_pos);
dep_list_tmp = dep_list_tmp-min(dep_list_tmp);
% delete invalid points
dep_list = dep_list_tmp;
[dose,dep_list] = delete_gt(dep_list);
% save dose-dep curve
save([dep_filepath,dep_name],'dose','dep_list')
disp(['Saved: ', dep_name])

%% 2. fitting GT
gt_name = ['gt',dep_name(3:end)];
gt_filepath = '.\gt_fit_files\'; 
dep_filepath = '.\gt_depth\';
is_flip = 0;

load([dep_filepath,dep_name]);
disp(['Loaded: ', dep_name])
dep_max = max(dep_list);
z0 = dep_list(:);
x0 = dose(:);
% % flip (if needed)
if is_flip
    z0 = flip(z0); x0 = flip(x0);
end
figure
plot(z0,'.-','MarkerSize',8)
title('Click break points (right)')
ylabel('Dep'),xlabel('Dose Index'), grid minor
disp('Total Index Length:')
disp(length(z0))
[x_put,~] = ginput(2);
index = floor(x_put(1)):floor(x_put(2));
close
% clip
z0_raw = z0; x0_raw = x0;
z0 = z0(index);
x0 = x0(index);

% graytable
ftype = fittype('poly3');
%     ftype = fittype('linearinterp');

gt_fit = fit(z0,x0,ftype);
gt_x(1) = fminbnd(@(x)abs(gt_fit(x)),0,255);
gt_z(1) = gt_fit(gt_x(1));
gt_x(2) = min([z0(end),fminbnd(@(x)abs(gt_fit(x)-255),0,255)]);
gt_z(2) = gt_fit(gt_x(2));
fit_tmp = @(x) (x(:)'>gt_x(1) & x(:)'<gt_x(2)).*...
               gt_fit(x)'+...
                (x(:)'>=gt_x(2))*gt_z(2)+...
                (x(:)'<=gt_x(1))*gt_z(1);
z2 = linspace(0,dep_max,100);
x2 = feval(fit_tmp,z2);

figure
plot(z0,x0,'.','MarkerSize',8),hold on
plot(z2,x2,'-')
xlabel('Depth Level')
ylabel('Dose Level')
axis tight, grid on
title({[dep_name];['拟合结果 (' type(ftype) ') 图上点击左键关闭（右/中键则不关）']})
[~,~,button]=ginput(1);
if button == 1, close; end
% dose curve
% ftype = fittype('power2');
ftype = fittype('poly6');
% ftype = fittype('linearinterp');
dose_fit = fit(x0,z0,ftype);
dose_x(1) = fminbnd(@(x)abs(dose_fit(x)),0,255);
dose_y(1) = dose_fit(dose_x(1));
dose_x(2) = min([x0(end),fminbnd(@(x)abs(dose_fit(x)-255),0,255)]);
dose_y(2) = dose_fit(dose_x(2));
fit_tmp = @(x) (x(:)'>dose_x(1) & x(:)'<dose_x(2)).*...
               dose_fit(x)'+...   
                (x(:)'>=dose_x(2))*dose_y(2)+...
                (x(:)'<=dose_x(1))*dose_y(1);
x2 = linspace(0,255,100);
z2 = feval(fit_tmp,x2);
figure
plot(x0,z0,'.','MarkerSize',8),hold on
plot(x2,z2,'-')
xlabel('Dose Level')
ylabel('Depth Level')
title({[dep_name];['拟合结果 (' type(ftype) ') 图上点击左键关闭（右/中键则不关）']})
axis tight, grid on
[~,~,button]=ginput(1);
if button == 1, close; end

% append model array
gt_model.gt_x = gt_x;
gt_model.gt_y = gt_z;
gt_model.gt_fit = gt_fit;
names = coeffnames(gt_fit);
gt_model.gt_coeff = zeros(1,length(names));
for jj = 1:length(names)
    gt_model.gt_coeff(jj) = eval(['gt_fit.' names{jj}]);
end
gt_model.dose_x = dose_x;
gt_model.dose_y = dose_y;
gt_model.dose_fit = dose_fit;
names = coeffnames(dose_fit);
gt_model.dose_coeff = zeros(1,length(names));
for jj = 1:length(names)
    gt_model.dose_coeff(jj) = eval(['dose_fit.' names{jj}]);
end
gt_model.dep_max = dep_max;


gt_model

save([gt_filepath,gt_name],"gt_model")
disp([gt_filepath,gt_name,' ','Saved.'])

